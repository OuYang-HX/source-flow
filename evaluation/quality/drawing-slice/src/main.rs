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
use std::{
    collections::{BTreeMap, BTreeSet},
    time::Instant,
};
type Span = [usize; 2];
type Def = (Span, bool, Vec<(Span, Span)>);
type Fault = String;
#[derive(Debug, Serialize)]
#[serde(tag = "status")]
enum Outcome {
    Solved { last: Span, graph: Vec<Def> },
    Unsupported,
    Exhausted,
}
#[derive(Serialize)]
struct Row {
    cap: Span,
    #[serde(flatten)]
    result: Outcome,
}
fn span(n: Node) -> Span {
    [n.start_byte(), n.end_byte()]
}
fn children(n: Node) -> Vec<Node> {
    n.children(&mut n.walk()).collect()
}
fn kinds(ns: &[Node], k: &[&str]) -> bool {
    ns.iter().map(Node::kind).eq(k.iter().copied())
}
use Outcome::{Exhausted, Unsupported};
type Check<T> = Result<T, Outcome>;
fn require(ok: bool) -> Check<()> {
    if ok { Ok(()) } else { Err(Unsupported) }
}
struct Method<'s> {
    text: &'s str,
    latest: HashMap<&'s str, Span>,
    history: BTreeMap<Span, Def>,
}
impl<'s> Method<'s> {
    fn name(&self, n: Node) -> &'s str {
        &self.text[n.byte_range()]
    }
    fn resolve(&self, n: Node) -> Check<Span> {
        require(n.kind() == "identifier")?;
        self.latest.get(self.name(n)).copied().ok_or(Unsupported)
    }
    fn reads(&self, n: Node, depth: usize, v: &mut Vec<(Span, Span)>) -> Check<()> {
        if depth > 16 {
            return Err(Exhausted);
        }
        match n.kind() {
            "identifier" => v.push((span(n), self.resolve(n)?)),
            "decimal_integer_literal" => {
                let s = self.name(n);
                require((s == "0" || !s.starts_with('0')) && s.parse::<i32>().is_ok())?;
            }
            "binary_expression" => {
                let c = children(n);
                require(c.len() == 3 && matches!(c[1].kind(), "+" | "-"))?;
                self.reads(c[0], depth + 1, v)?;
                self.reads(c[2], depth + 1, v)?;
            }
            _ => return Err(Unsupported),
        }
        Ok(())
    }
    fn define(&mut self, id: Node, value: Option<Node>, fresh: bool) -> Check<()> {
        require(id.kind() == "identifier" && self.latest.contains_key(self.name(id)) != fresh)?;
        let mut inputs = vec![];
        if let Some(rhs) = value {
            self.reads(rhs, 0, &mut inputs)?
        }
        self.latest.insert(self.name(id), span(id));
        self.history
            .insert(span(id), (span(id), value.is_none(), inputs));
        Ok(())
    }
    fn run(mut self, cap: Node) -> Check<Outcome> {
        if self.text.len() > 4096 {
            return Err(Exhausted);
        }
        let mut n = cap;
        let mut method = None;
        while let Some(p) = n.parent() {
            if p.kind() == "method_declaration" && method.is_none() {
                method = Some(p)
            }
            n = p;
        }
        require(!n.has_error() && cap.kind() == "identifier")?;
        let m = children(method.ok_or(Unsupported)?);
        require(kinds(
            &m,
            &["void_type", "identifier", "formal_parameters", "block"],
        ))?;
        let p = children(m[2]);
        require(p.len() >= 2)?;
        if p.len() > 33 {
            return Err(Exhausted);
        }
        for (i, x) in p[1..p.len() - 1].iter().enumerate() {
            if i % 2 == 1 {
                require(x.kind() == ",")?;
                continue;
            }
            let f = children(*x);
            require(
                x.kind() == "formal_parameter"
                    && kinds(&f, &["integral_type", "identifier"])
                    && self.name(f[0]) == "int",
            )?;
            self.define(f[1], None, true)?;
        }
        let b = children(m[3]);
        require(b.len() >= 2)?;
        if b.len() > 66 {
            return Err(Exhausted);
        }
        let mut root = None;
        for stmt in &b[1..b.len() - 1] {
            let c = children(*stmt);
            match stmt.kind() {
                "local_variable_declaration" => {
                    require(
                        kinds(&c, &["integral_type", "variable_declarator", ";"])
                            && self.name(c[0]) == "int",
                    )?;
                    let d = children(c[1]);
                    require(d.len() == 3 && d[1].kind() == "=")?;
                    self.define(d[0], Some(d[2]), true)?;
                }
                "expression_statement" => {
                    require(c.len() == 2 && c[1].kind() == ";")?;
                    let d = children(c[0]);
                    match c[0].kind() {
                        "assignment_expression" => {
                            require(d.len() == 3 && d[1].kind() == "=")?;
                            self.define(d[0], Some(d[2]), false)?;
                        }
                        "method_invocation" => {
                            require(
                                kinds(&d, &["identifier", "argument_list"])
                                    && self.name(d[0]) == "drawWidth",
                            )?;
                            let args = children(d[1]);
                            require(kinds(&args, &["(", "identifier", ")"]))?;
                            let resolved = self.resolve(args[1])?;
                            if args[1] == cap {
                                root = Some(resolved)
                            }
                        }
                        _ => return Err(Unsupported),
                    }
                }
                _ => return Err(Unsupported),
            }
        }
        let last = root.ok_or(Unsupported)?;
        let mut pending = vec![last];
        let mut seen = BTreeSet::new();
        while let Some(d) = pending.pop() {
            if !seen.insert(d) {
                continue;
            }
            if seen.len() > 64 {
                return Err(Exhausted);
            }
            pending.extend(self.history[&d].2.iter().map(|x| x.1));
        }
        Ok(Outcome::Solved {
            last,
            graph: seen.into_iter().map(|d| self.history[&d].clone()).collect(),
        })
    }
}
fn analyze(text: &str, node: Node) -> Row {
    let result = Method {
        text,
        latest: HashMap::new(),
        history: BTreeMap::new(),
    }
    .run(node)
    .unwrap_or_else(|reason| reason);
    Row {
        cap: span(node),
        result,
    }
}
type Cases = BTreeMap<String, Case>;
#[derive(Deserialize)]
struct Case {
    source: String,
}
fn scan(cases: &Cases, matcher: &CombinedScan<Grammar>, again: bool) -> Result<Vec<u8>, Fault> {
    let mut output = BTreeMap::new();
    for (key, case) in cases {
        let text = &case.source;
        let ast = Grammar::Java.ast_grep(text);
        let result = matcher.scan(&ast, false);
        if !result.diffs.is_empty() {
            return Err("unexpected rewrite".into());
        }
        let mut rows = vec![];
        let mut ranges = vec![];
        for (_, matches) in result.matches {
            for m in matches {
                let n = m
                    .get_env()
                    .get_match("WIDTH")
                    .ok_or("missing capture")?
                    .get_inner_node();
                if again {
                    ranges.push(span(n))
                } else {
                    rows.push(analyze(text, n))
                }
            }
        }
        if !ranges.is_empty() {
            let other = Grammar::Java.ast_grep(text);
            let root = other.root().get_inner_node();
            for [a, b] in ranges {
                let n = root
                    .descendant_for_byte_range(a, b)
                    .filter(|n| span(*n) == [a, b])
                    .ok_or("remap failed")?;
                rows.push(analyze(text, n));
            }
        }
        rows.sort_by_key(|r| r.cap);
        output.insert(key, rows);
    }
    serde_json::to_vec(&output).map_err(|e| e.to_string())
}
fn main() -> Result<(), Fault> {
    let cases: Cases =
        serde_json::from_str(include_str!("../cases.json")).map_err(|e| e.to_string())?;
    let rules: Vec<RuleConfig<Grammar>> =
        from_yaml_string(include_str!("../width.yml"), &GlobalRules::default())
            .map_err(|e| e.to_string())?;
    if rules.len() != 1 {
        return Err("rule count".into());
    }
    let scanner = CombinedScan::new(vec![&rules[0]]);
    let mut reference = None;
    for round in 0..=24 {
        for again in if round == 0 || round % 2 == 1 {
            [false, true]
        } else {
            [true, false]
        } {
            let start = Instant::now();
            let results = (0..16)
                .map(|_| scan(&cases, &scanner, again))
                .collect::<Result<Vec<_>, _>>()?;
            let ns = start.elapsed().as_nanos();
            let same = reference.get_or_insert_with(|| results[0].clone());
            if results.iter().any(|x| x != same) {
                return Err("unequal bytes".into());
            }
            use sha2::{Digest, Sha256};
            println!(
                "{}",
                serde_json::json!({"round":round,"again":again,"ns":ns,"sha256":format!("{:x}",Sha256::digest(same))})
            );
        }
    }
    println!(
        "{}",
        String::from_utf8(reference.ok_or("no run")?).map_err(|e| e.to_string())?
    );
    Ok(())
}
