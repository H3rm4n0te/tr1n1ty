defmodule DrainTest do
  use Conveyor.HiddenCase, async: false

  test "drain lets every job finish, then the queue is gone for good", %{name: name} do
    assert Conveyor.drain(name, 100) == {:error, :no_queue}

    empty = unique_name()
    {:ok, e} = Conveyor.start_queue(empty)
    assert Conveyor.drain(empty, 1_000) == {:ok, %{done: 0, failed: 0}}
    refute Process.alive?(e)

    {:ok, q} = Conveyor.start_queue(name, max_concurrency: 2)
    me = self()
    {:ok, :queued} = Conveyor.enqueue(name, :early, fn -> :early end)
    assert Conveyor.await(name, :early, 1_000) == {:done, :early}
    for id <- [:b1, :b2], do: {:ok, :queued} = Conveyor.enqueue(name, id, blocking_job(me, id))
    {:ok, :queued} = Conveyor.enqueue(name, :p1, fn -> :p1 end)
    {:ok, :queued} = Conveyor.enqueue(name, :p2, fn -> raise "p2" end)
    [j1, j2] = for id <- [:b1, :b2], do: wait_started(id)

    t = Task.async(fn -> Conveyor.drain(name, 3_000) end)
    Process.sleep(30)
    send(j1, :go)
    send(j2, :go)
    assert Task.await(t, 5_000) == {:ok, %{done: 3, failed: 1}}
    refute Process.alive?(q)

    Process.sleep(100)
    assert Conveyor.whereis(name) == nil
    assert Conveyor.status(name, :early) == {:error, :no_queue}
    assert {:ok, _} = Conveyor.start_queue(name)
    assert Conveyor.status(name, :early) == :not_found
    assert Conveyor.status(name, :p1) == :not_found
  end

  test "while draining: enqueue is rejected, status and await still work", %{name: name} do
    {:ok, _} = Conveyor.start_queue(name)
    me = self()
    {:ok, :queued} = Conveyor.enqueue(name, :b, blocking_job(me, :b))
    j = wait_started(:b)

    t = Task.async(fn -> Conveyor.drain(name, 3_000) end)
    Process.sleep(30)
    assert Conveyor.enqueue(name, :new, fn -> :new end) == {:error, :draining}
    assert Conveyor.enqueue(name, :b, fn -> :b end) == {:error, :draining}
    assert Conveyor.drain(name, 1_000) == {:error, :draining}
    assert Conveyor.status(name, :b) == :running
    assert Conveyor.status(name, :new) == :not_found
    w = Task.async(fn -> Conveyor.await(name, :b, 3_000) end)
    eventually(fn -> Conveyor.info(name).waiters == 1 end)

    send(j, :go)
    assert Task.await(w, 3_000) == {:done, {:released, :b}}
    assert Task.await(t, 5_000) == {:ok, %{done: 1, failed: 0}}
  end

  test "pending jobs keep starting during a drain, within max_concurrency", %{name: name} do
    {:ok, _} = Conveyor.start_queue(name, max_concurrency: 2)
    me = self()
    for id <- 1..5, do: {:ok, :queued} = Conveyor.enqueue(name, id, blocking_job(me, id))
    j1 = wait_started(1)
    j2 = wait_started(2)

    t = Task.async(fn -> Conveyor.drain(name, 5_000) end)
    Process.sleep(20)
    refute_started(3)
    send(j1, :go)
    j3 = wait_started(3)
    refute_started(4)
    assert Conveyor.info(name) == %{pending: 2, running: 2, waiters: 0, finished: 1}
    send(j2, :go)
    j4 = wait_started(4)
    refute_started(5)
    send(j3, :go)
    j5 = wait_started(5)
    send(j4, :go)
    send(j5, :go)
    assert Task.await(t, 5_000) == {:ok, %{done: 5, failed: 0}}
  end

  test "at the deadline running jobs are killed and pending jobs dropped", %{name: name} do
    {:ok, q} = Conveyor.start_queue(name, max_concurrency: 3)
    me = self()
    {:ok, :queued} = Conveyor.enqueue(name, "early", fn -> :early end)
    assert Conveyor.await(name, "early", 1_000) == {:done, :early}

    for id <- ["b", "a", "x", "d", "c"],
        do: {:ok, :queued} = Conveyor.enqueue(name, id, blocking_job(me, id))

    ja = wait_started("a")
    jb = wait_started("b")
    jx = wait_started("x")

    spawn(fn ->
      Process.sleep(40)
      send(jx, :go)
    end)

    started = System.monotonic_time(:millisecond)
    result = Conveyor.drain(name, 200)
    elapsed = System.monotonic_time(:millisecond) - started
    jd = wait_started("d")

    assert result == {:timeout, %{done: 1, failed: 0, killed: ["a", "b", "d"], dropped: ["c"]}}
    assert elapsed >= 200 and elapsed < 1_200, "drain took #{elapsed} ms"
    refute Enum.any?([ja, jb, jd], &Process.alive?/1)
    refute Process.alive?(q)
    refute_started("c", 50)
    Process.sleep(50)
    assert Conveyor.whereis(name) == nil
    assert Conveyor.status(name, "a") == {:error, :no_queue}
  end

  test "waiters of killed and dropped jobs get {:failed, :drain_timeout}", %{name: name} do
    {:ok, _} = Conveyor.start_queue(name, max_concurrency: 1)
    me = self()
    {:ok, :queued} = Conveyor.enqueue(name, :a, blocking_job(me, :a))
    {:ok, :queued} = Conveyor.enqueue(name, :b, fn -> :b end)
    wait_started(:a)

    for id <- [:a, :b, :a] do
      spawn(fn -> send(me, {:awaited, id, Conveyor.await(name, id, :infinity)}) end)
    end

    eventually(fn -> Conveyor.info(name).waiters == 3 end)

    assert Conveyor.drain(name, 100) ==
             {:timeout, %{done: 0, failed: 0, killed: [:a], dropped: [:b]}}

    assert_receive {:awaited, :a, {:failed, :drain_timeout}}, 1_000
    assert_receive {:awaited, :a, {:failed, :drain_timeout}}, 1_000
    assert_receive {:awaited, :b, {:failed, :drain_timeout}}, 1_000
  end
end
