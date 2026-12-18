defmodule StressTest do
  use Conveyor.HiddenCase, async: false

  @ids 60

  defp job(counters, i) do
    fn ->
      :counters.add(counters, i + 1, 1)

      cond do
        rem(i, 7) == 3 -> raise "bad #{i}"
        rem(i, 11) == 5 -> exit(:bye)
        rem(i, 13) == 1 -> throw({:t, i})
        rem(i, 4) == 0 -> Process.sleep(rem(i, 3)) && {:v, i}
        true -> {:v, i}
      end
    end
  end

  defp expected(i) do
    cond do
      rem(i, 7) == 3 -> {:failed, {:raised, "bad #{i}"}}
      rem(i, 11) == 5 -> {:failed, {:exit, :bye}}
      rem(i, 13) == 1 -> {:failed, {:thrown, {:t, i}}}
      true -> {:done, {:v, i}}
    end
  end

  test "seeded concurrent stress: every job runs exactly once", %{name: name} do
    :rand.seed(:exsss, {101, 202, 303})
    {:ok, _} = Conveyor.start_queue(name, max_concurrency: 4)
    counters = :counters.new(@ids, [:atomics])
    me = self()

    plans =
      for _p <- 1..40 do
        for _ <- 1..25, do: {:rand.uniform(@ids) - 1, :rand.uniform(4) == 1}
      end

    producers =
      for plan <- plans do
        spawn_monitor(fn ->
          res =
            for {i, wait?} <- plan do
              r = Conveyor.enqueue(name, i, job(counters, i))
              a = if wait?, do: Conveyor.await(name, i, 5_000), else: nil
              {i, r, a}
            end

          send(me, {:produced, self(), res})
        end)
      end

    all =
      Enum.flat_map(producers, fn {pid, ref} ->
        assert_receive {:DOWN, ^ref, :process, ^pid, :normal}, 10_000
        assert_received {:produced, ^pid, res}
        res
      end)

    ids = all |> Enum.map(&elem(&1, 0)) |> Enum.uniq() |> Enum.sort()

    for i <- ids do
      queued = Enum.count(all, fn {j, r, _} -> j == i and r == {:ok, :queued} end)
      assert queued == 1, "id #{i} was queued #{queued} times"
    end

    for {i, r, a} <- all do
      assert r in [{:ok, :queued}, {:ok, :duplicate}]
      if a != nil, do: assert(a == expected(i), "await #{i}: #{inspect(a)}")
    end

    for i <- ids, do: assert(Conveyor.await(name, i, 5_000) == expected(i))

    for i <- 0..(@ids - 1) do
      want = if i in ids, do: 1, else: 0
      assert :counters.get(counters, i + 1) == want, "job #{i} ran #{:counters.get(counters, i + 1)} times"
    end

    assert Conveyor.info(name) == %{pending: 0, running: 0, waiters: 0, finished: length(ids)}
  end

  test "no processes are leaked", %{name: name} do
    # warm up (loads code, starts lazily created processes)
    warm = unique_name()
    {:ok, _} = Conveyor.start_queue(warm)
    {:ok, :queued} = Conveyor.enqueue(warm, :w, fn -> :w end)
    {:done, :w} = Conveyor.await(warm, :w, 1_000)
    :ok = Conveyor.stop_queue(warm)
    Process.sleep(50)
    before = length(Process.list())

    {:ok, _} = Conveyor.start_queue(name, max_concurrency: 4)
    me = self()
    counters = :counters.new(@ids, [:atomics])
    for i <- 0..39, do: {:ok, :queued} = Conveyor.enqueue(name, i, job(counters, i))
    for i <- 0..39, do: Conveyor.await(name, i, 2_000)

    # three jobs that never finish, one pending behind them, and waiters
    for id <- [:x, :y, :z, :p], do: {:ok, :queued} = Conveyor.enqueue(name, id, blocking_job(me, id))
    for id <- [:x, :y, :z], do: wait_started(id)
    {:error, :timeout} = Conveyor.await(name, :x, 20)
    awaiter = spawn(fn -> Conveyor.await(name, :y, :infinity) end)
    eventually(fn -> Conveyor.info(name).waiters == 1 end)
    Process.exit(awaiter, :kill)

    assert Conveyor.stop_queue(name) == :ok

    eventually(fn -> length(Process.list()) <= before end, 1_000)
  end
end
