//! Standalone measurement driver. Works only on the preregistered data.
#![forbid(unsafe_code)]
use ast_grep_config::CombinedScan;
use ast_grep_core::tree_sitter::LanguageExt;
use drawing_ast_bridge::*;
use serde::Deserialize;
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::collections::BTreeMap;
use std::fs::{self, File};
use std::io::{BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::Instant;

const MANIFEST: &str = include_str!("../protocols/manifest.json");
const PLAN: &str = include_str!("../protocols/schedule.json");
const RULE: &str = include_str!("../protocols/width.yml");

fn hash(data: impl AsRef<[u8]>) -> String {
    format!("{:x}", Sha256::digest(data))
}
fn stash(out: &Path, ext: &str, bytes: &[u8]) -> String {
    let name = hash(bytes);
    let path = out.join(format!("{name}.{ext}"));
    if !path.exists() {
        fs::write(path, bytes).unwrap();
    }
    name
}
fn load(root: &Path, folder: &Path, files: &mut Sources) {
    assert!(folder.symlink_metadata().unwrap().is_dir());
    for e in fs::read_dir(folder).unwrap() {
        let e = e.unwrap();
        let path = e.path();
        let t = e.file_type().unwrap();
        assert!(!t.is_symlink());
        if t.is_dir() {
            load(root, &path, files);
        } else {
            assert!(t.is_file() && path.extension().unwrap() == "java");
            files.push((
                path.strip_prefix(root).unwrap().to_str().unwrap().into(),
                fs::read_to_string(path).unwrap(),
            ));
        }
    }
}
fn inputs(root: &Path, m: &Value) -> Sources {
    let mut files = Vec::new();
    load(root, &root.join("src"), &mut files);
    files.sort();
    let mut data = String::new();
    for (key, txt) in &files {
        data.push_str(&format!("{key}\0{}\n", hash(txt)))
    }
    assert_eq!(hash(&data), m["digest"].as_str().unwrap());
    files
}
#[derive(Deserialize)]
struct Stage {
    round: i32,
    group: String,
    direction: String,
    arms: Vec<String>,
}

fn cli(exe: &Path, root: &Path, rule: &Path) -> (Vec<u8>, Vec<Row>) {
    let mut child = Command::new(exe)
        .current_dir(root)
        .env_clear()
        .args(["scan", "--rule"])
        .arg(rule)
        .args([
            "--json=stream",
            "--threads",
            "1",
            "--no-ignore",
            "global",
            "--no-ignore",
            "parent",
            "src",
        ])
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .spawn()
        .expect("registered scanner");
    let mut stream = BufReader::new(child.stdout.take().unwrap());
    let mut raw = vec![];
    let mut rows = vec![];
    loop {
        let p = raw.len();
        if stream.read_until(b'\n', &mut raw).unwrap() == 0 {
            break;
        }
        rows.push(from_ndjson(&raw[p..]).expect("complete NDJSON line"));
    }
    assert!(child.wait().unwrap().success());
    (raw, rows)
}

fn main() {
    let argv: Vec<_> = std::env::args_os().skip(1).map(PathBuf::from).collect();
    assert_eq!(
        argv.len(),
        3,
        "arguments: data-folder new-results-folder scanner"
    );
    let root = argv[0].canonicalize().unwrap();
    let out = &argv[1];
    let exe = argv[2].canonicalize().unwrap();
    let rule_path = PathBuf::from("protocols/width.yml").canonicalize().unwrap();
    let manifest: Value = serde_json::from_str(MANIFEST).unwrap();
    assert_eq!(
        hash(fs::read(&exe).unwrap()),
        manifest["scanner"].as_str().unwrap()
    );
    assert_eq!(fs::read_to_string(&rule_path).unwrap(), RULE);
    assert_eq!(hash(RULE), manifest["rule"].as_str().unwrap());
    assert_eq!(hash(PLAN), manifest["plans"].as_str().unwrap());
    let plan: Vec<Stage> = serde_json::from_str(PLAN).unwrap();
    let mut groups = BTreeMap::new();
    let preload = Instant::now();
    for (name, group) in manifest["groups"].as_object().unwrap() {
        groups.insert(name.clone(), inputs(&root.join(name), group));
    }
    let preload_ns = preload.elapsed().as_nanos();
    let b = Instant::now();
    let config = rule(RULE);
    let scanner = CombinedScan::new(vec![&config]);
    let build_ns = b.elapsed().as_nanos();
    fs::create_dir(out).expect("output must be new");
    let raw_folder = out.join("records");
    fs::create_dir(&raw_folder).unwrap();
    let runtime = json!({
        "grammarAbi":Grammar::Java.get_ts_language().abi_version(),
        "minimumAbi":tree_sitter::MIN_COMPATIBLE_LANGUAGE_VERSION,
        "maximumAbi":tree_sitter::LANGUAGE_VERSION,
        "preloadAndIntegrityNs":preload_ns,"ruleSetupNs":build_ns,
        "plan":hash(PLAN),"rule":hash(RULE),"manifest":hash(MANIFEST)
    });
    fs::write(
        out.join("runtime.json"),
        serde_json::to_vec_pretty(&runtime).unwrap(),
    )
    .unwrap();
    let mut log = File::create(out.join("times.jsonl")).unwrap();
    for stage in plan {
        let sources = groups.get_mut(&stage.group).unwrap();
        let reversed = stage.direction == "reverse";
        if reversed {
            sources.reverse()
        }
        let folder = root.join(&stage.group);
        for label in stage.arms {
            let mut parsed = sources.len();
            let mut extra = 0;
            let mut stream = None;
            let mut tail = None;
            let (mut rows, ns) = if label == "cli" {
                let start = Instant::now();
                let (raw, mut rows) = cli(&exe, &folder, &rule_path);
                let elapsed = start.elapsed().as_nanos();
                let start = Instant::now();
                extra = reparse(sources, &mut rows, false);
                tail = Some(start.elapsed().as_nanos());
                stream = Some(raw);
                parsed = 0;
                (rows, elapsed)
            } else {
                let start = Instant::now();
                let mut rows = scan(sources, &scanner, label == "single");
                match label.as_str() {
                    "double-hit" | "double-all" => {
                        extra = reparse(sources, &mut rows, label == "double-all")
                    }
                    "match" | "single" => (),
                    _ => unreachable!(),
                }
                (rows, start.elapsed().as_nanos())
            };
            rows.sort_by(|a, b| a.key.cmp(&b.key));
            let keys = rows.iter().map(|r| &r.key).collect::<Vec<_>>();
            let record = json!({"group":stage.group,"round":stage.round,"direction":stage.direction,
                "arm":label,"elapsedNs":ns,"replayNs":tail,"initialNativeParses":parsed,
                "freshParses":extra,"matches":rows.len(),
                "keys":hash(serde_json::to_vec(&keys).unwrap()),
                "rows":stash(&raw_folder,"json",&serde_json::to_vec(&rows).unwrap()),
                "cliNDJSON":stream.as_ref().map(|v|stash(&raw_folder,"ndjson",v)),
                "cliBytes":stream.as_ref().map(Vec::len)});
            writeln!(log, "{record}").unwrap();
        }
        if reversed {
            sources.reverse()
        }
    }
}
