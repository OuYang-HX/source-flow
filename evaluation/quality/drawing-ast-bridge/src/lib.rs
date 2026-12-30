//! A one-rule structural probe on small, fixed Java drawing texts.
//! Owned spans survive each parse. Tree nodes never outlive their owner.
#![forbid(unsafe_code)]
use ast_grep_config::{CombinedScan, GlobalRules, RuleConfig, from_yaml_string};
use ast_grep_core::matcher::PatternBuilder;
use ast_grep_core::tree_sitter::{LanguageExt, StrDoc, TSLanguage};
use ast_grep_core::{Language, Pattern, PatternError};
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use tree_sitter::Node;

#[derive(Clone, Copy, Debug, Deserialize, PartialEq, Eq, Serialize)]
pub enum Grammar {
    Java,
}

impl LanguageExt for Grammar {
    fn get_ts_language(&self) -> TSLanguage {
        tree_sitter_java::LANGUAGE.into()
    }
}
impl Language for Grammar {
    fn kind_to_id(&self, kind: &str) -> u16 {
        self.get_ts_language().id_for_node_kind(kind, true)
    }
    fn field_to_id(&self, name: &str) -> Option<u16> {
        self.get_ts_language()
            .field_id_for_name(name)
            .map(|n| n.get())
    }
    fn build_pattern(&self, b: &PatternBuilder) -> Result<Pattern, PatternError> {
        b.build(|s| StrDoc::try_new(s, *self))
    }
}
pub fn rule(yaml: &str) -> RuleConfig<Grammar> {
    let mut rules = from_yaml_string(yaml, &GlobalRules::default()).expect("valid registered rule");
    assert_eq!(rules.len(), 1);
    rules.remove(0)
}

type Bytes = [usize; 2];
#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord, Serialize)]
pub struct Span {
    pub bytes: Bytes,
    pub start: Bytes,
    pub end: Bytes,
}
#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord, Serialize)]
pub struct Key {
    pub file: String,
    pub at: Span,
    pub capture: Span,
    #[serde(rename = "ruleId")]
    pub rule_id: String,
    pub language: String,
    pub text: String,
    pub width: String,
}
#[derive(Debug, PartialEq, Eq, Serialize)]
pub struct Row {
    pub key: Key,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub detail: Option<Detail>,
}

#[derive(Debug, PartialEq, Eq, Serialize)]
pub struct Decl {
    role: &'static str,
    at: Bytes,
}
#[derive(Debug, PartialEq, Eq, Serialize)]
pub struct Mention {
    declaration: Bytes,
    at: Bytes,
    role: &'static str,
    inside: bool,
}
#[derive(Debug, PartialEq, Eq, Serialize)]
#[serde(tag = "status", rename_all = "kebab-case")]
pub enum Detail {
    Syntax,
    OutsideMethod,
    UnsupportedScope,
    Unmapped,
    Ok {
        kind: String,
        method: Bytes,
        name: Bytes,
        declarations: Vec<Decl>,
        references: Vec<Mention>,
    },
}
fn bytes(n: Node<'_>) -> Bytes {
    [n.start_byte(), n.end_byte()]
}
fn span(n: Node<'_>, text: &str) -> Span {
    let at = |p: tree_sitter::Point, b: usize| [p.row, text[b - p.column..b].chars().count()];
    Span {
        bytes: bytes(n),
        start: at(n.start_position(), n.start_byte()),
        end: at(n.end_position(), n.end_byte()),
    }
}
fn named(n: Node<'_>) -> impl Iterator<Item = Node<'_>> {
    (0..n.named_child_count() as u32).filter_map(move |i| n.named_child(i))
}
fn has_field(parent: Node<'_>, field: &str, n: Node<'_>) -> bool {
    parent.child_by_field_name(field) == Some(n)
}

// Deliberately shallow. A mention is a token in one of a small set of expression
// positions, with the spelling of a single earlier direct local or parameter.
// It does not assert a resolved symbol, definite assignment or liveness.
pub fn structure(root: Node<'_>, cap: Node<'_>, text: &str) -> Detail {
    if root.has_error() {
        return Detail::Syntax;
    }
    let mut method = cap;
    while method.kind() != "method_declaration" {
        if matches!(
            method.kind(),
            "lambda_expression" | "class_body" | "constructor_declaration" | "static_initializer"
        ) {
            return if method.kind() == "lambda_expression" {
                Detail::UnsupportedScope
            } else {
                Detail::OutsideMethod
            };
        }
        let Some(p) = method.parent() else {
            return Detail::OutsideMethod;
        };
        method = p;
    }
    let (Some(name), Some(params), Some(body)) = (
        method.child_by_field_name("name"),
        method.child_by_field_name("parameters"),
        method.child_by_field_name("body"),
    ) else {
        return Detail::UnsupportedScope;
    };
    if body.start_byte() > cap.start_byte() || cap.end_byte() > body.end_byte() {
        return Detail::UnsupportedScope;
    }
    let mut declarations = Vec::new();
    let mut references = Vec::new();
    let mut names = HashMap::new();
    let mut stack = vec![method];
    while let Some(n) = stack.pop() {
        if n == method {
            stack.extend([body, params]);
            continue;
        }
        let Some(p) = n.parent() else {
            return Detail::UnsupportedScope;
        };
        match n.kind() {
            "class_body"
            | "lambda_expression"
            | "class_declaration"
            | "interface_declaration"
            | "enum_declaration"
            | "record_declaration"
            | "method_declaration"
            | "constructor_declaration"
            | "catch_clause"
            | "resource"
            | "spread_parameter"
            | "receiver_parameter"
            | "enhanced_for_statement"
            | "instanceof_expression"
            | "switch_expression"
            | "labeled_statement"
            | "update_expression"
            | "method_reference"
            | "annotation"
            | "marker_annotation" => return Detail::UnsupportedScope,
            "local_variable_declaration" if p != body => return Detail::UnsupportedScope,
            "formal_parameter" | "variable_declarator" => {
                let Some(id) = n.child_by_field_name("name") else {
                    return Detail::UnsupportedScope;
                };
                let role = if p == params && n.kind() == "formal_parameter" {
                    "parameter"
                } else if p.kind() == "local_variable_declaration"
                    && n.kind() == "variable_declarator"
                {
                    "local"
                } else {
                    return Detail::UnsupportedScope;
                };
                if id.kind() != "identifier"
                    || names.insert(&text[id.byte_range()], bytes(id)).is_some()
                {
                    return Detail::UnsupportedScope;
                }
                declarations.push(Decl {
                    role,
                    at: bytes(id),
                });
            }
            "identifier" => {
                if let Some(&declaration) = names.get(&text[n.byte_range()]) {
                    if declaration == bytes(n) {
                        continue;
                    }
                    let role = match p.kind() {
                        "method_invocation" if has_field(p, "name", n) => continue,
                        "field_access" if has_field(p, "field", n) => continue,
                        "assignment_expression" if has_field(p, "left", n) => {
                            if p.child_by_field_name("operator").map(|op| op.kind()) != Some("=") {
                                return Detail::UnsupportedScope;
                            }
                            "assign"
                        }
                        "assignment_expression"
                        | "argument_list"
                        | "binary_expression"
                        | "variable_declarator"
                        | "method_invocation"
                        | "field_access"
                        | "parenthesized_expression"
                        | "return_statement"
                        | "ternary_expression"
                        | "unary_expression"
                        | "cast_expression"
                        | "array_access" => "read",
                        _ => return Detail::UnsupportedScope,
                    };
                    references.push(Mention {
                        declaration,
                        at: bytes(n),
                        role,
                        inside: cap.start_byte() <= n.start_byte()
                            && n.end_byte() <= cap.end_byte(),
                    });
                }
            }
            _ => {}
        }
        let begin = stack.len();
        stack.extend(named(n));
        stack[begin..].reverse();
    }
    Detail::Ok {
        kind: cap.kind().to_owned(),
        method: bytes(method),
        name: bytes(name),
        declarations,
        references,
    }
}

pub type Sources = Vec<(String, String)>;

pub fn scan(sources: &Sources, scanner: &CombinedScan<'_, Grammar>, direct: bool) -> Vec<Row> {
    let mut rows = vec![];
    for (file, text) in sources {
        let ast = Grammar::Java.ast_grep(text);
        let result = scanner.scan(&ast, false);
        assert!(result.diffs.is_empty());
        let root = ast.root().get_inner_node();
        for (cfg, matches) in result.matches {
            for m in matches {
                let target = m.get_inner_node();
                let width = m
                    .get_env()
                    .get_match("WIDTH")
                    .expect("registered WIDTH")
                    .get_inner_node();
                let key = Key {
                    file: file.clone(),
                    at: span(target, text),
                    capture: span(width, text),
                    rule_id: cfg.id.clone(),
                    language: "Java".into(),
                    text: text[target.byte_range()].into(),
                    width: text[width.byte_range()].into(),
                };
                let detail = direct.then(|| structure(root, width, text));
                rows.push(Row { key, detail });
            }
        }
    }
    rows
}

// Resolve byte coordinates on a fresh tree, once per file, never once per hit.
pub fn reparse(sources: &Sources, rows: &mut [Row], all: bool) -> usize {
    let mut groups: HashMap<String, Vec<usize>> = HashMap::new();
    for (i, r) in rows.iter().enumerate() {
        groups.entry(r.key.file.clone()).or_default().push(i);
    }
    let mut count = 0;
    for (file, text) in sources {
        let group = groups.get(file);
        if !all && group.is_none() {
            continue;
        }
        count += 1;
        let ast = Grammar::Java.ast_grep(text);
        let root = ast.root().get_inner_node();
        if let Some(indices) = group {
            for &i in indices {
                let key = &rows[i].key;
                let [a, b] = key.capture.bytes;
                rows[i].detail = Some(
                    root.descendant_for_byte_range(a, b)
                        .filter(|n| {
                            bytes(*n) == [a, b] && text.get(a..b) == Some(key.width.as_str())
                        })
                        .map(|n| structure(root, n, text))
                        .unwrap_or(Detail::Unmapped),
                );
            }
        }
    }
    count
}

#[derive(Deserialize)]
struct Pos {
    line: usize,
    column: usize,
}
#[derive(Deserialize)]
struct Offsets {
    start: usize,
    end: usize,
}
#[derive(Deserialize)]
struct Range {
    #[serde(rename = "byteOffset")]
    offset: Offsets,
    start: Pos,
    end: Pos,
}
impl From<Range> for Span {
    fn from(r: Range) -> Span {
        Span {
            bytes: [r.offset.start, r.offset.end],
            start: [r.start.line, r.start.column],
            end: [r.end.line, r.end.column],
        }
    }
}
#[derive(Deserialize)]
struct Variable {
    text: String,
    range: Range,
}
#[derive(Deserialize)]
struct Single {
    #[serde(rename = "WIDTH")]
    width: Variable,
}
#[derive(Deserialize)]
struct Meta {
    single: Single,
}
#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct Cli {
    file: String,
    rule_id: String,
    language: String,
    text: String,
    range: Range,
    meta_variables: Meta,
}
pub fn from_ndjson(line: &[u8]) -> Result<Row, serde_json::Error> {
    let r: Cli = serde_json::from_slice(line)?;
    let v = r.meta_variables.single.width;
    let file = r
        .file
        .strip_prefix("./")
        .unwrap_or(&r.file)
        .replace('\\', "/");
    Ok(Row {
        key: Key {
            file,
            rule_id: r.rule_id,
            language: r.language,
            text: r.text,
            at: r.range.into(),
            width: v.text,
            capture: v.range.into(),
        },
        detail: None,
    })
}
