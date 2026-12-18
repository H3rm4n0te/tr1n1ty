# Example runs of the original `bin/tabfmt`

Run from the project folder. Each command is followed by its output (stdout and stderr together), then its exit code.

    $ ./bin/tabfmt examples/inventory.txt
        sku   item         qty  price
        A-10  hammer        12   9.95
        A-2   screwdriver   40    3.5
        B-7   saw            3     24
        C-1   drill          7  89.00
        A-1   nails        500   0.02
        (exit code 0)

    $ ./bin/tabfmt -d , examples/people.csv
        name           dept    salary  start
        Ana Lima       ops       4200  2019-03-01
        Kowalski, Jan  dev     5150.5  2021-11-15
        Mia            dev       4980  2018-07-30
        Ole            sales           2023-01-09
        Zoë            ops    3999.99  2020-05-20
        (exit code 0)

    $ ./bin/tabfmt -d , -c name,salary -s salary:nr examples/people.csv
        name            salary
        Kowalski, Jan   5150.5
        Mia               4980
        Ana Lima          4200
        Zoë            3999.99
        Ole
        (exit code 0)

    $ ./bin/tabfmt -s sku:v -r examples/inventory.txt
        sku   item         qty  price
        ----  -----------  ---  -----
        A-1   nails        500   0.02
        A-2   screwdriver   40    3.5
        A-10  hammer        12   9.95
        B-7   saw            3     24
        C-1   drill          7  89.00
        (exit code 0)

    $ ./bin/tabfmt -c item,qty,price --sum examples/inventory.txt
        item         qty   price
        hammer        12    9.95
        screwdriver   40     3.5
        saw            3      24
        drill          7   89.00
        nails        500    0.02
        -----------  ---  ------
        SUM          562  126.47
        (exit code 0)

    $ ./bin/tabfmt -w 6 -d , examples/people.csv
        name    dept   salary  start
        Ana L…  ops      4200  2019-…
        Kowal…  dev    5150.5  2021-…
        Mia     dev      4980  2018-…
        Ole     sales          2023-…
        Zoë     ops    3999.…  2020-…
        (exit code 0)

    $ ./bin/tabfmt -c 9 examples/inventory.txt
        tabfmt: unknown column '9'
        (exit code 2)

