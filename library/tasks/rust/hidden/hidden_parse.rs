use pulse::*;

fn err(line: &str) -> ParseError {
    match parse_line(line) {
        Err(e) => e,
        Ok(r) => panic!("{line:?} should fail, got {r:?}"),
    }
}

fn ok(line: &str) -> Record {
    parse_line(line).unwrap_or_else(|e| panic!("{line:?} should parse: {e:?}")).unwrap()
}

#[test]
fn numbers() {
    for v in ["abc", "9223372036854775808", "-9223372036854775809", "+5", "-", "1_000", "1.5", "0x10", "--1", "1-"] {
        assert_eq!(err(&format!("1 cpu {v}")), ParseError::BadValue(v.to_string()), "value {v}");
        assert_eq!(err(&format!("{v} cpu 1")), ParseError::BadTimestamp(v.to_string()), "timestamp {v}");
    }
    let r = ok("-9223372036854775808 cpu 9223372036854775807");
    assert_eq!((r.ts, r.value), (i64::MIN, i64::MAX));
    let r = ok("\t-5\t\tcpu   -0  \r");
    assert_eq!((r.ts, r.value), (-5, 0));
    let r = ok("007 cpu -12");
    assert_eq!((r.ts, r.value), (7, -12));
    // timestamp is checked before the series and the value
    assert_eq!(err("x Cpu y"), ParseError::BadTimestamp("x".into()));
}

#[test]
fn tags() {
    for line in [
        "1 cpu{host} 1",
        "1 cpu{host=a 1",
        "1 cpu{host=a,} 1",
        "1 cpu{,host=a} 1",
        "1 cpu{=a} 1",
        "1 cpu{host=} 1",
        "1 cpu{Host=a} 1",
        "1 cpu{host=a/b} 1",
        "1 cpu{host=a}x 1",
        "1 cpu{a=1}{b=2} 1",
        "1 cpu{a=1}} 1",
        "1 cpu{a==1} 1",
        "1 cpu{ 1",
    ] {
        assert!(matches!(err(line), ParseError::BadTag(_)), "{line}: {:?}", parse_line(line));
    }
    assert!(matches!(err("1 Cpu{host=a} 1"), ParseError::BadMetric(_)));
    assert!(matches!(err("1 {host=a} 1"), ParseError::BadMetric(_)));
    let r = ok("1 cpu{} 1");
    assert!(r.key.tags().is_empty());
    let r = ok("1 cpu{host=Web-1.a_b,dc=x} 1");
    assert_eq!(r.key.tag("host"), Some("Web-1.a_b"));
    assert_eq!(r.key.tag("dc"), Some("x"));
    assert!(matches!(parse_series("cpu{host"), Err(ParseError::BadTag(_))));
}

#[test]
fn duplicate_tags() {
    assert_eq!(err("1 cpu{host=a,host=b} 1"), ParseError::DuplicateTag("host".into()));
    assert_eq!(err("1 cpu{host=a,dc=x,host=a} 1"), ParseError::DuplicateTag("host".into()));
    assert_eq!(parse_series("m{a=1,b=2,a=3}"), Err(ParseError::DuplicateTag("a".into())));
    assert!(parse_series("m{a=1,b=1}").is_ok());
}

#[test]
fn reader_line_numbers() {
    let text = "# header\n\n1 a 1\n2 b\n   \n3 a 3\n# x\n4 A 4\n5 a 5";
    let mut r = RecordReader::new(text.as_bytes());
    let items: Vec<_> = r.by_ref().collect();
    assert_eq!(items.len(), 5);
    assert_eq!(items[0].as_ref().unwrap().ts, 1);
    assert_eq!(items[1], Err(LineError { line: 4, error: ParseError::FieldCount(2) }));
    assert_eq!(items[2].as_ref().unwrap().ts, 3);
    assert_eq!(items[3], Err(LineError { line: 8, error: ParseError::BadMetric("A".into()) }));
    assert_eq!(items[4].as_ref().unwrap().ts, 5);
    assert_eq!(r.lines_read(), 9);

    let crlf = "# c\r\n\r\n1 a 1\r\nbad\r\n";
    let items: Vec<_> = RecordReader::new(crlf.as_bytes()).collect();
    assert_eq!(items[1], Err(LineError { line: 4, error: ParseError::FieldCount(1) }));

    let (_, stats) = ingest_parallel(vec!["# h\n\n1 a 1\n".to_string(), "\n2 a 1\n# t\n".to_string()], 1).unwrap();
    assert_eq!(stats, Stats { records: 2, skipped: 4 });
    let e = ingest_parallel(vec!["1 a 1\n".to_string(), "# h\n\n1 a\n".to_string()], 1).unwrap_err();
    assert_eq!(e, Error::Parse { chunk: 1, line: 3, error: ParseError::FieldCount(2) });
}
