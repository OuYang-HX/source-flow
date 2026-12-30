#[derive(Deserialize)]
struct Input {
    id: String,
    before: String,
    after: String,
}
fn discover(a: &str, b: &str) -> Edit<String> {
    let p = a
        .chars()
        .zip(b.chars())
        .take_while(|(x, y)| x == y)
        .map(|(x, _)| x.len_utf8())
        .sum::<usize>();
    let tail = a[p..]
        .chars()
        .rev()
        .zip(b[p..].chars().rev())
        .take_while(|(x, y)| x == y)
        .map(|(x, _)| x.len_utf8())
        .sum::<usize>();
    Edit {
        position: p,
        deleted_length: a.len() - p - tail,
        inserted_text: b.as_bytes()[p..b.len() - tail].to_vec(),
    }
}
type Snapshot = (Tree, Vec<u8>);
fn fresh(s: &str, scanner: &CombinedScan<Grammar>) -> Result<Snapshot, Fault> {
    let t = Grammar::Java.ast_grep(s);
    let b = scan(&t, scanner)?;
    Ok((t, b))
}
fn same(t: &Tree, r: &Tree, s: &str) -> bool {
    let n = t.root().get_inner_node();
    t.root().get_doc().get_source() == s && !n.has_error() && equal(n, r.root().get_inner_node())
}
fn main() -> Result<(), Fault> {
    let cases: Vec<Input> = serde_json::from_str(include_str!("../cases.json")).unwrap();
    let rules: Vec<RuleConfig<Grammar>> =
        from_yaml_string(include_str!("../width.yml"), &GlobalRules::default()).unwrap();
    assert_eq!(rules.len(), 1);
    let scanner = CombinedScan::new(vec![&rules[0]]);
    for c in cases {
        let cached = fresh(&c.before, &scanner)?;
        let reference = fresh(&c.after, &scanner)?;
        let control = fresh(&c.before, &scanner)?;
        for mode in ["both", "cached"] {
            for round in 0..=24 {
                for edit in if round == 0 || round % 2 == 1 {
                    [true, false]
                } else {
                    [false, true]
                } {
                    let start = Instant::now();
                    let result = (|| -> Result<_, Fault> {
                        let owned = if mode == "both" {
                            Some(fresh(&c.before, &scanner)?)
                        } else {
                            None
                        };
                        let old = owned.as_ref().unwrap_or(&cached);
                        let new = if edit {
                            let change = discover(&c.before, &c.after);
                            let mut tree = old.0.clone();
                            tree.edit(change)?;
                            let bytes = scan(&tree, &scanner)?;
                            (tree, bytes)
                        } else {
                            fresh(&c.after, &scanner)?
                        };
                        Ok((owned, new))
                    })();
                    let ns = start.elapsed().as_nanos();
                    let mut row = serde_json::json!({"id":c.id,"mode":mode,"round":round,"edit":edit,"ns":ns});
                    let (owned, new) = result.map_err(|e| {
                        row["error"] = "analysis".into();
                        println!("{row}");
                        e
                    })?;
                    let old = owned.as_ref().unwrap_or(&cached);
                    let ok = same(&old.0, &control.0, &c.before)
                        && old.1 == control.1
                        && same(&new.0, &reference.0, &c.after)
                        && new.1 == reference.1;
                    row["ok"] = ok.into();
                    for (key, snap) in [("before", old), ("after", &new)] {
                        row[key] = format!("{:x}", Sha256::digest(&snap.1)).into();
                        if round == 0 || !ok {
                            row[format!("{key}_bytes")] =
                                std::str::from_utf8(&snap.1).unwrap().into()
                        }
                    }
                    println!("{row}");
                    if !ok {
                        return Err("mismatch".into());
                    }
                }
            }
        }
        for round in 0..=24 {
            for clone in if round == 0 || round % 2 == 1 {
                [true, false]
            } else {
                [false, true]
            } {
                let start = Instant::now();
                let (ns, ok) = if clone {
                    let t = std::hint::black_box(cached.0.clone());
                    (start.elapsed().as_nanos(), same(&t, &control.0, &c.before))
                } else {
                    let d = std::hint::black_box(discover(&c.before, &c.after));
                    let ns = start.elapsed().as_nanos();
                    let mut s = c.before.clone();
                    s.replace_range(
                        d.position..d.position + d.deleted_length,
                        std::str::from_utf8(&d.inserted_text).unwrap(),
                    );
                    (ns, s == c.after)
                };
                println!(
                    "{}",
                    serde_json::json!({"id":c.id,"round":round,"clone":clone,"ns":ns,"ok":ok})
                );
                if !ok {
                    return Err("component".into());
                }
            }
        }
    }
    Ok(())
}
