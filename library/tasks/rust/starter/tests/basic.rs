//! Visible tests. Run with `cargo test --offline`.

use pulse::*;

fn key(metric: &str, tags: &[(&str, &str)]) -> SeriesKey {
    SeriesKey::new(metric, tags.iter().map(|(k, v)| (k.to_string(), v.to_string())).collect())
}

#[test]
fn parses_a_simple_line() {
    let rec = parse_line("1700000000 http.requests{host=web-1} 17").unwrap().unwrap();
    assert_eq!(rec.ts, 1_700_000_000);
    assert_eq!(rec.value, 17);
    assert_eq!(rec.key.metric(), "http.requests");
    assert_eq!(rec.key.tag("host"), Some("web-1"));
}

#[test]
fn skips_blank_and_comment_lines() {
    assert_eq!(parse_line("   ").unwrap(), None);
    assert_eq!(parse_line("# a comment").unwrap(), None);
}

#[test]
fn wrong_field_count_is_an_error() {
    assert_eq!(parse_line("1 cpu").unwrap_err(), ParseError::FieldCount(2));
    assert_eq!(parse_line("1 cpu 2 3").unwrap_err(), ParseError::FieldCount(4));
}

#[test]
fn bad_metric_is_an_error() {
    assert_eq!(parse_line("1 Cpu 2").unwrap_err(), ParseError::BadMetric("Cpu".into()));
}

#[test]
fn display_sorts_tags() {
    assert_eq!(key("cpu", &[("host", "a"), ("dc", "x")]).to_string(), "cpu{dc=x,host=a}");
    assert_eq!(key("cpu", &[]).to_string(), "cpu");
}

#[test]
fn store_sums_duplicate_timestamps() {
    let mut s = Store::new();
    for v in [1, 2, 3] {
        s.insert(Record { ts: 10, key: key("hits", &[]), value: v }).unwrap();
    }
    assert_eq!(s.len(), 1);
    assert_eq!(s.points(), 1);
    assert_eq!(s.series(&key("hits", &[])).unwrap().get(&10), Some(&6));
}

#[test]
fn rollup_positive_timestamps() {
    let mut s = Store::new();
    for (ts, v) in [(0, 1), (5, 2), (12, 3), (31, 4)] {
        s.insert(Record { ts, key: key("hits", &[]), value: v }).unwrap();
    }
    let b = s.rollup(&key("hits", &[]), 10, None).unwrap();
    assert_eq!(
        b,
        vec![
            Bucket { start: 0, count: 2, sum: 3, min: 1, max: 2 },
            Bucket { start: 10, count: 1, sum: 3, min: 3, max: 3 },
            Bucket { start: 30, count: 1, sum: 4, min: 4, max: 4 },
        ]
    );
}

#[test]
fn reader_yields_records() {
    let text = "1 a 1\n2 b{x=1} 2\n3 a 3\n";
    let recs: Vec<Record> = RecordReader::new(text.as_bytes()).map(|r| r.unwrap()).collect();
    assert_eq!(recs.len(), 3);
    assert_eq!(recs[1].key, key("b", &[("x", "1")]));
}

#[test]
fn ingest_single_worker() {
    let chunks = vec!["1 a 1\n2 a 2\n".to_string(), "2 a 5\n".to_string()];
    let (store, stats) = ingest_parallel(chunks, 1).unwrap();
    assert_eq!(stats, Stats { records: 3, skipped: 0 });
    assert_eq!(store.series(&key("a", &[])).unwrap().get(&2), Some(&7));
}
