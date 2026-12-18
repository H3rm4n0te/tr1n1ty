//! `pulse` command line tool. See `usage()` and TASK.md.

use std::fs;
use std::process::ExitCode;

use pulse::{ingest_parallel, parse_series, Error, Query, QueryError, Stats, Store};

const USAGE: &str = "usage: pulse [--jobs N] <check|series|rollup|query> [options] FILE...";

fn usage_error(msg: &str) -> ExitCode {
    eprintln!("error: {msg}");
    eprintln!("{USAGE}");
    ExitCode::from(2)
}

fn data_error(msg: &str) -> ExitCode {
    eprintln!("error: {msg}");
    ExitCode::from(1)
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
        Error::Parse { chunk, line, error } => format!("{}:{line}: {error}", files[chunk]),
        other => other.to_string(),
    })
}

fn int_arg(opt: &str, val: &str) -> Result<i64, String> {
    pulse_int(val).ok_or_else(|| format!("{opt} needs an integer, got '{val}'"))
}

/// Same integer syntax as the line format.
fn pulse_int(s: &str) -> Option<i64> {
    let digits = s.strip_prefix('-').unwrap_or(s);
    if digits.is_empty() || !digits.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    s.parse().ok()
}

fn main() -> ExitCode {
    match run(std::env::args().skip(1).collect()) {
        Ok(code) => code,
        Err(msg) => usage_error(&msg),
    }
}

/// `Err` = usage error (exit 2).
fn run(args: Vec<String>) -> Result<ExitCode, String> {
    let mut i = 0;
    let mut jobs = 1;
    if args.get(i).map(String::as_str) == Some("--jobs") {
        let val = args.get(i + 1).ok_or("--jobs needs a value")?;
        jobs = match pulse_int(val) {
            Some(n) if n >= 1 => n as usize,
            _ => return Err(format!("--jobs needs a positive integer, got '{val}'")),
        };
        i += 2;
    }
    let command = args.get(i).ok_or("missing command")?.clone();
    i += 1;
    if !matches!(command.as_str(), "check" | "series" | "rollup" | "query") {
        return Err(format!("unknown command {command}"));
    }

    // Command options.
    let mut series = None;
    let mut width = None;
    let mut from = None;
    let mut to = None;
    while i < args.len() && args[i].starts_with("--") {
        let opt = args[i].as_str();
        if command != "rollup" || !matches!(opt, "--series" | "--width" | "--from" | "--to") {
            return Err(format!("unknown option {opt}"));
        }
        let val = args.get(i + 1).ok_or_else(|| format!("{opt} needs a value"))?;
        match opt {
            "--series" => series = Some(parse_series(val).map_err(|e| format!("bad --series: {e}"))?),
            "--width" => width = Some(int_arg(opt, val)?),
            "--from" => from = Some(int_arg(opt, val)?),
            _ => to = Some(int_arg(opt, val)?),
        }
        i += 2;
    }

    let mut query = None;
    if command == "query" {
        let text = args.get(i).ok_or("query needs a QUERY argument")?;
        query = Some(text.parse::<Query>().map_err(|e| e.to_string())?);
        i += 1;
    }
    let range = match (from, to) {
        (Some(f), Some(t)) if f < t => Some((f, t)),
        (Some(_), Some(_)) => return Err("--from must be less than --to".into()),
        (None, None) => None,
        _ => return Err("--from and --to must be given together".into()),
    };
    if command == "rollup" {
        match width {
            None => return Err("rollup needs --width".into()),
            Some(w) if w <= 0 => return Err("--width must be positive".into()),
            _ => {}
        }
        if series.is_none() {
            return Err("rollup needs --series".into());
        }
    }
    let files = &args[i..];
    if files.is_empty() {
        return Err("no input files".into());
    }

    let (store, stats) = match load(files, jobs) {
        Ok(x) => x,
        Err(msg) => return Ok(data_error(&msg)),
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
        "rollup" => match store.rollup(series.as_ref().unwrap(), width.unwrap(), range) {
            Ok(buckets) => {
                for b in buckets {
                    println!("{} {} {} {} {}", b.start, b.count, b.sum, b.min, b.max);
                }
            }
            Err(e) => return Ok(data_error(&e.to_string())),
        },
        _ => match store.query(query.as_ref().unwrap()) {
            Ok(rows) => {
                for row in rows {
                    let labels: Vec<String> = row.labels.iter().map(|(k, v)| format!("{k}={v}")).collect();
                    println!("{{{}}} {}", labels.join(","), row.value);
                }
            }
            Err(QueryError::Overflow) => return Ok(data_error("overflow")),
            Err(e) => return Ok(data_error(&e.to_string())),
        },
    }
    Ok(ExitCode::SUCCESS)
}
