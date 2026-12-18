# Vendored libraries

Downloaded once from Maven Central (https://repo1.maven.org/maven2/) and verified against the
`.sha1` files published next to each jar. The build is fully offline; do not add or replace jars.

| jar | version | sha1 | sha256 |
|-----|---------|------|--------|
| kotlinx-coroutines-core-jvm-1.11.0.jar | 1.11.0 | 3d57dc678bd8d72a60e7adf0eca5c54e3f4f4b79 | d1d75aa01dffbb4d1c520e67e4c4e7f5f6174718e7cb4632412503f2f0e604fa |
| kotlinx-coroutines-test-jvm-1.11.0.jar | 1.11.0 | 1dfe8ce2b805d913922f283b386895bd0979dfcb | d4f7ee71da708af4719dceb6d3200c8f9dc5146ea1a812cb628ed53c64196f96 |
| junit-4.13.2.jar | 4.13.2 | 8ac9e16d933b6fb43bc7f576336b8f4d7eb5ba12 | 8e495b634469d64fb8acfa3495a065cbacc8a0fff55ce1e31007be4c16dc57d3 |
| hamcrest-core-1.3.jar | 1.3 | 42a25dc3219429f0e5d060061f71acb49bf010a0 | 66fdef91e9739348df7a096aa384a5685f4e875584cce89386a7a47251c4d8e9 |

- `kotlinx-coroutines-core-jvm` / `kotlinx-coroutines-test-jvm`: org.jetbrains.kotlinx (Apache-2.0)
- `junit`: junit:junit (EPL-1.0), `hamcrest-core`: org.hamcrest (BSD-3-Clause)

The Kotlin standard library comes with `kotlinc` (Kotlin 2.5.0); Java 21.
