use pulse::*;

fn q(s: &str) -> Query {
    s.parse().unwrap_or_else(|e| panic!("{s:?} should parse: {e:?}"))
}

fn qerr(s: &str) -> QueryError {
    match s.parse::<Query>() {
        Err(e) => e,
        Ok(q) => panic!("{s:?} should fail, got {q:?}"),
    }
}

fn eq(k: &str, v: &str) -> Matcher {
    Matcher::Eq(k.into(), v.into())
}

fn ne(k: &str, v: &str) -> Matcher {
    Matcher::Ne(k.into(), v.into())
}

const DATA: &str = "\
# ts series value
0 cpu{host=a,dc=x} 1
5 cpu{host=a,dc=x} 2
10 cpu{dc=x,host=a} 4
0 cpu{host=b,dc=x} 10
20 cpu{host=b,dc=x} 20
0 cpu{host=c} 100
30 cpu{host=c} 200
0 cpu 1000
40 cpu 2000
0 mem{host=a} 7
-5 cpu{host=b,dc=y} 50
10 cpu{host=a,dc=x} 3
";

fn store() -> Store {
    ingest_parallel(vec![DATA.to_string()], 1).unwrap().0
}

fn rows(query: &str) -> Vec<(Vec<(String, String)>, i64)> {
    store().query(&q(query)).unwrap_or_else(|e| panic!("{query}: {e:?}")).into_iter().map(|r| (r.labels, r.value)).collect()
}

fn l(pairs: &[(&str, &str)]) -> Vec<(String, String)> {
    pairs.iter().map(|(k, v)| (k.to_string(), v.to_string())).collect()
}

#[test]
fn parse_valid() {
    assert_eq!(q("sum(cpu)"), Query { agg: Agg::Sum, metric: "cpu".into(), matchers: vec![], by: vec![], range: None });
    assert_eq!(
        q("max(http.requests{code!=200,host=web-1}) by (host,dc) range -10..3600"),
        Query {
            agg: Agg::Max,
            metric: "http.requests".into(),
            matchers: vec![ne("code", "200"), eq("host", "web-1")],
            by: vec!["host".into(), "dc".into()],
            range: Some((-10, 3600)),
        }
    );
    assert_eq!(
        q("  count ( cpu { host = a , dc != x } ) by ( host )  range 0 .. 5 "),
        q("count(cpu{host=a,dc!=x})by(host)range 0..5")
    );
    assert_eq!(q("min(cpu{})"), q("min(cpu)"));
    assert_eq!(q("\tsum(cpu) range -9223372036854775808..9223372036854775807").range, Some((i64::MIN, i64::MAX)));
    assert_eq!(q("count(_x.y{a_b=A-b.c_9})").matchers, vec![eq("a_b", "A-b.c_9")]);
    assert_eq!(q("sum(cpu) by (dc)").by, vec!["dc".to_string()]);
}

#[test]
fn parse_errors() {
    for s in [
        "", "   ", "sum", "sum(", "sum()", "sum(cpu", "sum cpu", "sum(cpu) by", "sum(cpu) by ()", "sum(cpu) by (host,)",
        "sum(cpu) by (host,host)", "sum(cpu) range 5", "sum(cpu) range 1..x", "sum(cpu) range ..5", "sum(cpu) extra",
        "sum(Cpu)", "sum(cpu{host})", "sum(cpu{host=})", "sum(cpu{host=a,})", "sum(cpu{host=a)", "sum(cpu{host!a})",
        "sum(cpu{host=a/b})", "sum(cpu) range 0..99999999999999999999", "sum(cpu) range 0..10 by (host)",
        "SUM(cpu)", "sum(cpu))", "sum(cpu) by (Host)", "sum(cpu) range 0 . . 5", "sum(cpu) range - 5..6", "(cpu)",
    ] {
        assert!(matches!(qerr(s), QueryError::Syntax(_)), "{s:?}: {:?}", qerr(s));
    }
    assert_eq!(qerr("avg(cpu)"), QueryError::UnknownAgg("avg".into()));
    assert_eq!(qerr("  rate (cpu) by (host)"), QueryError::UnknownAgg("rate".into()));
    assert_eq!(qerr("sum(cpu) range 5..5"), QueryError::BadRange { from: 5, to: 5 });
    assert_eq!(qerr("sum(cpu) range 10..-10"), QueryError::BadRange { from: 10, to: -10 });
}

#[test]
fn matchers() {
    assert_eq!(rows("sum(cpu{host=a})"), vec![(l(&[]), 10)]);
    // != also matches series without the tag
    assert_eq!(rows("sum(cpu{dc!=x})"), vec![(l(&[]), 100 + 200 + 1000 + 2000 + 50)]);
    assert_eq!(rows("sum(cpu{host!=a,dc=x})"), vec![(l(&[]), 30)]);
    assert_eq!(rows("sum(cpu{host=a,host=b})"), vec![]);
    assert_eq!(rows("sum(cpu{host=zzz})"), vec![]);
    assert_eq!(rows("sum(nosuch)"), vec![]);
    assert_eq!(rows("sum(mem)"), vec![(l(&[]), 7)]);
    assert_eq!(rows("sum(cpu{dc=x,host=b})"), vec![(l(&[]), 30)]);
}

#[test]
fn group_by() {
    assert_eq!(rows("sum(cpu) by (dc)"), vec![(l(&[("dc", "")]), 3300), (l(&[("dc", "x")]), 40), (l(&[("dc", "y")]), 50)]);
    assert_eq!(
        rows("sum(cpu) by (host)"),
        vec![(l(&[("host", "")]), 3000), (l(&[("host", "a")]), 10), (l(&[("host", "b")]), 80), (l(&[("host", "c")]), 300)]
    );
    assert_eq!(
        rows("count(cpu{host!=c}) by (host,dc)"),
        vec![
            (l(&[("host", ""), ("dc", "")]), 2),
            (l(&[("host", "a"), ("dc", "x")]), 3),
            (l(&[("host", "b"), ("dc", "x")]), 2),
            (l(&[("host", "b"), ("dc", "y")]), 1),
        ]
    );
    assert_eq!(
        rows("max(cpu) by (dc,host)"),
        vec![
            (l(&[("dc", ""), ("host", "")]), 2000),
            (l(&[("dc", ""), ("host", "c")]), 200),
            (l(&[("dc", "x"), ("host", "a")]), 7),
            (l(&[("dc", "x"), ("host", "b")]), 20),
            (l(&[("dc", "y"), ("host", "b")]), 50),
        ]
    );
    // groups without points in the range are left out
    assert_eq!(rows("sum(cpu) by (host) range 20..40"), vec![(l(&[("host", "b")]), 20), (l(&[("host", "c")]), 200)]);
    assert_eq!(rows("sum(cpu) by (nope)"), vec![(l(&[("nope", "")]), 3390)]);
}

#[test]
fn aggregates_and_range() {
    // duplicate timestamps were summed on ingest: cpu{dc=x,host=a} has points 0:1, 5:2, 10:7
    assert_eq!(rows("count(cpu{host=a})"), vec![(l(&[]), 3)]);
    assert_eq!(rows("max(cpu{host=a})"), vec![(l(&[]), 7)]);
    assert_eq!(rows("min(cpu)"), vec![(l(&[]), 1)]);
    assert_eq!(rows("count(cpu)"), vec![(l(&[]), 10)]);
    assert_eq!(rows("sum(cpu)"), vec![(l(&[]), 3390)]);
    assert_eq!(rows("sum(cpu) range 0..10"), vec![(l(&[]), 1 + 2 + 10 + 100 + 1000)]);
    assert_eq!(rows("count(cpu) range -5..0"), vec![(l(&[]), 1)]);
    assert_eq!(rows("min(cpu) range 10..41"), vec![(l(&[]), 7)]);
    assert_eq!(rows("max(cpu) range 41..100"), vec![]);
}

#[test]
fn sum_overflow() {
    let text = format!("1 big{{s=a}} {}\n2 big{{s=b}} 1\n3 big{{s=c}} -1\n1 huge{{s=a}} {}\n1 huge{{s=b}} 1\n", i64::MAX, i64::MAX);
    for _ in 0..5 {
        let (s, _) = ingest_parallel(vec![text.clone()], 1).unwrap();
        // exact total fits, whatever order the series are visited in
        assert_eq!(s.query(&q("sum(big)")).unwrap(), vec![Row { labels: vec![], value: i64::MAX }]);
        assert_eq!(s.query(&q("sum(huge)")), Err(QueryError::Overflow));
        assert_eq!(s.query(&q("max(huge)")).unwrap()[0].value, i64::MAX);
        assert_eq!(s.query(&q("count(huge)")).unwrap()[0].value, 2);
        assert_eq!(s.query(&q("sum(huge) by (s)")).unwrap().len(), 2);
    }
}
