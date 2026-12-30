//! Only the registered teaching data, held as text.
use ast_grep_config::CombinedScan;
use ast_grep_core::tree_sitter::LanguageExt;
use drawing_ast_bridge::*;
use serde_json::{Value, json};

const RULE: &str = include_str!("../protocols/width.yml");

#[test]
fn panel_answer_for_three_parse_strategies() {
    let layout = include_str!("../protocols/Layout.java");
    let panel = include_str!("../protocols/Panel.java");
    let inputs = vec![
        ("Layout.java".into(), layout.to_owned()),
        ("Panel.java".into(), panel.to_owned()),
    ];
    let config = rule(RULE);
    let scanner = CombinedScan::new(vec![&config]);
    let rows = scan(&inputs, &scanner, true);
    assert_eq!(rows.len(), 4);
    for row in &rows {
        let [a, b] = row.key.capture.bytes;
        assert_eq!(panel.get(a..b), Some(row.key.width.as_str()));
        assert!(matches!(row.detail, Some(Detail::Ok { .. })));
    }
    for (all, n) in [(true, 2), (false, 1)] {
        let mut unbound = scan(&inputs, &scanner, false);
        assert_eq!(reparse(&inputs, &mut unbound, all), n);
        assert_eq!(rows, unbound);
    }
}

#[test]
fn registration_controls() {
    let frozen: Value = serde_json::from_str(include_str!("controls.json")).unwrap();
    let inputs: Sources = serde_json::from_value(frozen["sources"].clone()).unwrap();
    let config = rule(RULE);
    let scanner = CombinedScan::new(vec![&config]);
    let mut actual = scan(&inputs, &scanner, true);
    actual.sort_by(|a, b| a.key.cmp(&b.key));
    let want = &frozen["truth"];
    assert_eq!(&json!(actual), want);
    // Bypassing CombinedScan loses the explicit ignore comment.
    let raw = inputs
        .iter()
        .map(|(_, s)| {
            Grammar::Java
                .ast_grep(s)
                .root()
                .find_all(&config.matcher)
                .count()
        })
        .sum::<usize>();
    assert_eq!(raw, actual.len() + 1);
}

#[test]
fn stale_width_does_not_become_evidence() {
    let inputs = vec![(
        "Panel.java".into(),
        include_str!("../protocols/Panel.java").into(),
    )];
    let config = rule(RULE);
    let scanner = CombinedScan::new(vec![&config]);
    let mut rows = scan(&inputs, &scanner, false);
    rows[0].key.capture.bytes[1] -= 1;
    reparse(&inputs, &mut rows, false);
    assert_eq!(rows[0].detail, Some(Detail::Unmapped));
}
