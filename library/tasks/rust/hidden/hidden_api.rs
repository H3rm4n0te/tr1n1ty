//! Public API must be unchanged (compile-time check).
use std::collections::BTreeMap;
use std::str::FromStr;

use pulse::*;

#[test]
fn api_signatures() {
    let _: fn(&str) -> Result<Option<Record>, ParseError> = parse_line;
    let _: fn(&str) -> Result<SeriesKey, ParseError> = parse_series;
    let _: fn(Vec<String>, usize) -> Result<(Store, Stats), Error> = ingest_parallel;
    let _: fn() -> Store = Store::new;
    let _: fn(&mut Store, Record) -> Result<(), Error> = Store::insert;
    let _: fn(&mut Store, Store) -> Result<(), Error> = Store::merge;
    let _: fn(&Store) -> usize = Store::len;
    let _: fn(&Store) -> bool = Store::is_empty;
    let _: fn(&Store) -> usize = Store::points;
    let _: for<'a> fn(&'a Store) -> Vec<&'a SeriesKey> = Store::keys;
    let _: for<'a, 'b> fn(&'a Store, &'b SeriesKey) -> Option<&'a BTreeMap<i64, i64>> = Store::series;
    let _: fn(&Store, &SeriesKey, i64, Option<(i64, i64)>) -> Result<Vec<Bucket>, Error> = Store::rollup;
    let _: fn(&Store, &Query) -> Result<Vec<Row>, QueryError> = Store::query;
    let _: fn(&str) -> Result<Query, QueryError> = <Query as FromStr>::from_str;
    let _: fn(usize) -> Pool = Pool::new;
    let _: fn(Pool) = Pool::join;
    let _: fn(&SeriesKey) -> &str = SeriesKey::metric;
    let _: fn(&SeriesKey) -> &[(String, String)] = SeriesKey::tags;
    let _: for<'a, 'b> fn(&'a SeriesKey, &'b str) -> Option<&'a str> = SeriesKey::tag;
    let _: fn(&'static [u8]) -> RecordReader<&'static [u8]> = RecordReader::new;
    let _: fn(&RecordReader<&'static [u8]>) -> usize = RecordReader::lines_read;

    let k = SeriesKey::new("cpu", vec![("host".to_string(), "a".to_string())]);
    let k2 = SeriesKey::new(String::from("cpu"), Vec::new());
    assert!(k != k2);
    let s = Store::new();
    let _: usize = s.iter().count();
    let pool = Pool::new(2);
    pool.execute(|| {});
    pool.execute(move || drop(k2));
    // (join is exercised by the pool tests)
    std::mem::forget(pool);

    let rec = Record { ts: 1, key: k.clone(), value: 2 };
    let _ = Bucket { start: 0, count: 1u64, sum: 2i64, min: 2i64, max: 2i64 };
    let _ = Stats { records: 1u64, skipped: 0u64 };
    let _ = LineError { line: 1usize, error: ParseError::FieldCount(1usize) };
    let _ = Row { labels: vec![("a".to_string(), "b".to_string())], value: 1i64 };
    let _ = Query { agg: Agg::Sum, metric: "cpu".into(), matchers: vec![], by: vec![], range: Some((0i64, 1i64)) };
    let _ = rec;

    fn pe(e: ParseError) -> u8 {
        match e {
            ParseError::FieldCount(_) => 0,
            ParseError::BadTimestamp(_) => 1,
            ParseError::BadMetric(_) => 2,
            ParseError::BadTag(_) => 3,
            ParseError::DuplicateTag(_) => 4,
            ParseError::BadValue(_) => 5,
            ParseError::Io(_) => 6,
        }
    }
    fn ee(e: Error) -> u8 {
        match e {
            Error::Parse { chunk: _, line: _, error: _ } => 0,
            Error::Overflow => 1,
            Error::BadWidth(_) => 2,
        }
    }
    fn qe(e: QueryError) -> u8 {
        match e {
            QueryError::Syntax(_) => 0,
            QueryError::UnknownAgg(_) => 1,
            QueryError::BadRange { from: _, to: _ } => 2,
            QueryError::Overflow => 3,
        }
    }
    fn ag(a: Agg) -> u8 {
        match a {
            Agg::Sum => 0,
            Agg::Count => 1,
            Agg::Min => 2,
            Agg::Max => 3,
        }
    }
    fn ma(m: Matcher) -> u8 {
        match m {
            Matcher::Eq(_, _) => 0,
            Matcher::Ne(_, _) => 1,
        }
    }
    assert_eq!(pe(ParseError::Io(String::new())), 6);
    assert_eq!(ee(Error::BadWidth(0)), 2);
    assert_eq!(qe(QueryError::Overflow), 3);
    assert_eq!(ag(Agg::Max), 3);
    assert_eq!(ma(Matcher::Ne("a".into(), "b".into())), 1);
    // Errors implement std::error::Error + Display.
    let _: Box<dyn std::error::Error> = Box::new(ParseError::FieldCount(1));
    let _: Box<dyn std::error::Error> = Box::new(Error::Overflow);
    let _: Box<dyn std::error::Error> = Box::new(QueryError::Overflow);
    let _: Box<dyn std::error::Error> = Box::new(LineError { line: 1, error: ParseError::FieldCount(1) });
}
