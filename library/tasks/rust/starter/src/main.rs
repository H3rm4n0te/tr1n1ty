//! `pulse` command line tool. See `usage()` and TASK.md.

use std::fs;
use std::process::ExitCode;

use pulse::{ingest_parallel, parse_series, Error, Stats, Store};

const USAGE: &str = "usage: pulse [--jobs N] <check|series|rollup> [options] FILE...";

fn usage_error(msg: &str) -> ExitCode {
    eprintln!("error: {msg}");
    eprintln!("{USAGE}");
    ExitCode::from(2)
}

/// Reads every file and ingests it (file i = chunk i).
fn load(files: &[String], jobs: usize) -> Result<(Store, Stats), String> {
    let mut chunks = Vec::new();
    for f in files {
        match fs::read_to_string(f) {
            Ok(text) => chunks.push(text),
            Err(_) => return Err(format!("cannot read {f}")),
        }
    }
    ingest_parallel(chunks, jobs).map_err(|e| match e {
        Error::Parse { line, error, .. } => format!("line {line}: {error}"),
        other => other.to_string(),
    })
}

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let mut i = 0;
    let mut jobs = 1;
    if args.get(i).map(String::as_str) == Some("--jobs") {
        jobs = args[i + 1].parse().unwrap();
        i += 2;
    }
    let command = match args.get(i) {
        Some(c) => c.clone(),
        None => return usage_error("missing command"),
    };
    i += 1;

    // Command options.
    let mut series = None;
    let mut width = None;
    let mut from = None;
    let mut to = None;
    while i < args.len() && args[i].starts_with("--") {
        let opt = args[i].as_str();
        let val = &args[i + 1];
        match (command.as_str(), opt) {
            ("rollup", "--series") => series = Some(val.clone()),
            ("rollup", "--width") => width = Some(val.parse::<i64>().unwrap()),
            ("rollup", "--from") => from = Some(val.parse::<i64>().unwrap()),
            ("rollup", "--to") => to = Some(val.parse::<i64>().unwrap()),
            _ => return usage_error(&format!("unknown option {opt}")),
        }
        i += 2;
    }
    let files = &args[i..];
    if files.is_empty() {
        return usage_error("no input files");
    }

    match command.as_str() {
        "check" | "series" => {}
        "rollup" => {
            if series.is_none() || width.is_none() {
                return usage_error("rollup needs --series and --width");
            }
        }
        other => return usage_error(&format!("unknown command {other}")),
    }

    let (store, stats) = match load(files, jobs) {
        Ok(x) => x,
        Err(msg) => {
            eprintln!("error: {msg}");
            return ExitCode::from(1);
        }
    };

    match command.as_str() {
        "check" => {
            println!("ok: {} records, {} series, {} points", stats.records, store.len(), store.points());
        }
        "series" => {
            for key in store.keys() {
                println!("{key}");
            }
        }
        "rollup" => {
            let key = match parse_series(series.as_deref().unwrap()) {
                Ok(k) => k,
                Err(e) => return usage_error(&format!("bad --series: {e}")),
            };
            let range = match (from, to) {
                (Some(f), Some(t)) => Some((f, t)),
                _ => None,
            };
            match store.rollup(&key, width.unwrap(), range) {
                Ok(buckets) => {
                    for b in buckets {
                        println!("{} {} {} {} {}", b.start, b.count, b.sum, b.min, b.max);
                    }
                }
                Err(e) => {
                    eprintln!("error: {e}");
                    return ExitCode::from(1);
                }
            }
        }
        _ => unreachable!(),
    }
    ExitCode::SUCCESS
}
