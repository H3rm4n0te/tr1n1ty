defmodule CrashTest do
  use Conveyor.HiddenCase, async: false

  test "jobs whose process exits are recorded as {:exit, reason}", %{name: name} do
    {:ok, _} = Conveyor.start_queue(name, max_concurrency: 3)
    me = self()
    {:ok, :queued} = Conveyor.enqueue(name, :boom, fn -> exit(:boom) end)
    {:ok, :queued} = Conveyor.enqueue(name, :shut, fn -> exit({:shutdown, :bye}) end)
    {:ok, :queued} = Conveyor.enqueue(name, :victim, blocking_job(me, :victim))
    victim = wait_started(:victim)

    waiter = Task.async(fn -> Conveyor.await(name, :victim, 2_000) end)
    eventually(fn -> Conveyor.info(name).waiters == 1 end)
    Process.exit(victim, :kill)

    assert Task.await(waiter, 3_000) == {:failed, {:exit, :killed}}
    assert Conveyor.await(name, :boom, 1_000) == {:failed, {:exit, :boom}}
    assert Conveyor.await(name, :shut, 1_000) == {:failed, {:exit, {:shutdown, :bye}}}
    assert Conveyor.status(name, :victim) == {:failed, {:exit, :killed}}
  end

  test "crashed jobs free their slot", %{name: name} do
    {:ok, _} = Conveyor.start_queue(name, max_concurrency: 2)
    for i <- 1..4, do: {:ok, :queued} = Conveyor.enqueue(name, i, fn -> exit(:bad) end)
    {:ok, :queued} = Conveyor.enqueue(name, :after, fn -> :fine end)
    assert Conveyor.await(name, :after, 1_000) == {:done, :fine}
    for i <- 1..4, do: assert(Conveyor.await(name, i, 1_000) == {:failed, {:exit, :bad}})
    assert Conveyor.info(name) == %{pending: 0, running: 0, waiters: 0, finished: 5}
  end
end
