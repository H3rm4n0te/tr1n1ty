defmodule IdempotencyTest do
  use Conveyor.HiddenCase, async: false

  test "an id that is running is a duplicate", %{name: name} do
    {:ok, _} = Conveyor.start_queue(name, max_concurrency: 1)
    me = self()
    assert {:ok, :queued} = Conveyor.enqueue(name, :a, blocking_job(me, :a))
    p = wait_started(:a)
    assert Conveyor.enqueue(name, :a, blocking_job(me, :a)) == {:ok, :duplicate}
    assert Conveyor.status(name, :a) == :running
    send(p, :go)
    assert Conveyor.await(name, :a, 1_000) == {:done, {:released, :a}}
    refute_started(:a, 100)
    assert Conveyor.info(name) == %{pending: 0, running: 0, waiters: 0, finished: 1}
  end

  test "an id that finished is a duplicate", %{name: name} do
    {:ok, _} = Conveyor.start_queue(name)
    c = :counters.new(1, [])
    {:ok, :queued} = Conveyor.enqueue(name, "ok", fn -> :counters.add(c, 1, 1); :first end)
    {:ok, :queued} = Conveyor.enqueue(name, "bad", fn -> raise "nope" end)
    assert Conveyor.await(name, "ok", 1_000) == {:done, :first}
    assert Conveyor.await(name, "bad", 1_000) == {:failed, {:raised, "nope"}}
    assert Conveyor.enqueue(name, "ok", fn -> :counters.add(c, 1, 1); :second end) == {:ok, :duplicate}
    assert Conveyor.enqueue(name, "bad", fn -> :fixed end) == {:ok, :duplicate}
    Process.sleep(50)
    assert :counters.get(c, 1) == 1
    assert Conveyor.status(name, "ok") == {:done, :first}
    assert Conveyor.status(name, "bad") == {:failed, {:raised, "nope"}}
    assert Conveyor.info(name) == %{pending: 0, running: 0, waiters: 0, finished: 2}
  end

  test "an enqueue that timed out and was retried runs the job once", %{name: name} do
    {:ok, qpid} = Conveyor.start_queue(name, max_concurrency: 1, call_timeout: 50)
    c = :counters.new(1, [])
    :sys.suspend(qpid)

    t = Task.async(fn -> Conveyor.enqueue(name, :job, fn -> :counters.add(c, 1, 1); :ran end) end)
    assert Task.await(t, 2_000) == {:error, :timeout}

    :sys.resume(qpid)
    assert Conveyor.await(name, :job, 1_000) == {:done, :ran}
    Process.sleep(100)
    assert :counters.get(c, 1) == 1
    assert Conveyor.info(name) == %{pending: 0, running: 0, waiters: 0, finished: 1}
  end
end
