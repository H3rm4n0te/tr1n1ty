# Patches applied to bin/ledgerchk -> bin/ledgerchk.patched

```
0x00001378: 1f bc 00 f1 -> 1f 7c 00 f1  # item length check: cmp x0,#47 -> cmp x0,#31 (items over 31 chars overflowed a 32-byte buffer)
0x000015a0: 20 00 80 52 -> 60 00 80 52  # check with invalid records: mov w0,#1 -> mov w0,#3 (requested exit status 3)
0x000015bc: 3f 98 0f f1 -> 3f 9c 0f f1  # quantity range: cmp x1,#998 -> #999 so qty-1 <= 999 accepts 1000
0x00001694: 61 0a 00 54 -> 60 0a 00 54  # duplicate-id check ran when strict==0: b.ne -> b.eq
0x00001c23: 1f -> 1e  # days-per-month table in .rodata: April 31 -> 30
```
