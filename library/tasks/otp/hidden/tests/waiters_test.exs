defmodule WaitersTest do
  use Conveyor.HiddenCase, async: false

  test "an await that timed out is no longer a waiter", %{name: name} do
    {:ok, _} = Conveyor.start_queue(name)
    me = self()
    {:ok, :queued} = Conveyor.enqueue(name, :slow, blocking_job(me, :slow))
    p = wait_started(:slow)

    for t <- [40, 20, 0] do
      started = System.monotonic_time(:millisecond)
      assert Conveyor.await(name, :slow, t) == {:error, :timeout}
      assert System.monotonic_time(:millisecond) - started < t + 1_000
      assert Conveyor.info(name).waiters == 0
    end

    send(p, :go)
    assert Conveyor.await(name, :slow, 1_000) == {:done, {:released, :slow}}
    assert Conveyor.info(name).waiters == 0
  end

  test "a waiter that died is forgotten", %{name: name} do
    {:ok, _} = Conveyor.start_queue(name)
    me = self()
    {:ok, :queued} = Conveyor.enqueue(name, :slow, blocking_job(me, :slow))
    p = wait_started(:slow)

    waiters =
      for i <- 1..3 do
        spawn(fn -> send(me, {:awaited, i, Conveyor.await(name, :slow, :infinity)}) end)
      end

    eventually(fn -> Conveyor.info(name).waiters == 3 end)
    [w1, w2, _w3] = waiters
    Process.exit(w1, :kill)
    Process.exit(w2, :kill)
    eventually(fn -> Conveyor.info(name).waiters == 1 end)

    send(p, :go)
    assert_receive {:awaited, 3, {:done, {:released, :slow}}}, 1_000
    assert Conveyor.info(name) == %{pending: 0, running: 0, waiters: 0, finished: 1}
  end
end
