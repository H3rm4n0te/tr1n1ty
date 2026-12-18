defmodule SupervisionTest do
  use Conveyor.HiddenCase, async: false

  defp restarted(name, old) do
    eventually(fn ->
      case Conveyor.whereis(name) do
        pid when is_pid(pid) and pid != old -> Process.alive?(pid) && pid
        _ -> false
      end
    end)
  end

  test "killing a queue kills its running jobs", %{name: name} do
    {:ok, q} = Conveyor.start_queue(name, max_concurrency: 3)
    me = self()
    for id <- [:a, :b, :c], do: {:ok, :queued} = Conveyor.enqueue(name, id, blocking_job(me, id))
    jobs = for id <- [:a, :b, :c], do: wait_started(id)
    Process.exit(q, :kill)
    eventually(fn -> not Enum.any?(jobs, &Process.alive?/1) end, 500)
  end

  test "stop_queue kills running jobs before it returns", %{name: name} do
    {:ok, _} = Conveyor.start_queue(name, max_concurrency: 2)
    me = self()
    for id <- [:a, :b, :c], do: {:ok, :queued} = Conveyor.enqueue(name, id, blocking_job(me, id))
    jobs = for id <- [:a, :b], do: wait_started(id)
    assert Conveyor.stop_queue(name) == :ok
    refute Enum.any?(jobs, &Process.alive?/1)
    refute_started(:c, 50)
  end

  test "a killed queue is restarted with the same options", %{name: name} do
    {:ok, q} = Conveyor.start_queue(name, max_concurrency: 3)
    Process.exit(q, :kill)
    new = restarted(name, q)
    assert is_pid(new)

    me = self()
    for id <- 1..4, do: {:ok, :queued} = Conveyor.enqueue(name, id, blocking_job(me, id))
    jobs = for id <- 1..3, do: wait_started(id)
    refute_started(4)
    assert Conveyor.info(name) == %{pending: 1, running: 3, waiters: 0, finished: 0}

    # and again
    Process.exit(new, :kill)
    third = restarted(name, new)
    assert is_pid(third)
    eventually(fn -> not Enum.any?(jobs, &Process.alive?/1) end, 500)
    assert {:ok, :queued} = Conveyor.enqueue(name, :x, fn -> :x end)
    assert Conveyor.await(name, :x, 1_000) == {:done, :x}
  end

  test "stop_queue is final and forgets the results", %{name: name} do
    {:ok, q} = Conveyor.start_queue(name)
    {:ok, :queued} = Conveyor.enqueue(name, :a, fn -> 1 end)
    assert Conveyor.await(name, :a, 1_000) == {:done, 1}
    assert Conveyor.stop_queue(name) == :ok
    refute Process.alive?(q)
    Process.sleep(50)
    assert Conveyor.whereis(name) == nil
    assert Conveyor.status(name, :a) == {:error, :no_queue}
    assert {:ok, _} = Conveyor.start_queue(name)
    assert Conveyor.status(name, :a) == :not_found
    assert Conveyor.info(name) == %{pending: 0, running: 0, waiters: 0, finished: 0}
  end

  test "results survive queue crashes", %{name: name} do
    {:ok, q} = Conveyor.start_queue(name)
    {:ok, :queued} = Conveyor.enqueue(name, "a", fn -> %{answer: 42} end)
    {:ok, :queued} = Conveyor.enqueue(name, "b", fn -> raise ArgumentError, "bad b" end)
    assert Conveyor.await(name, "a", 1_000) == {:done, %{answer: 42}}
    assert Conveyor.await(name, "b", 1_000) == {:failed, {:raised, "bad b"}}

    Process.exit(q, :kill)
    q2 = restarted(name, q)
    assert Conveyor.status(name, "a") == {:done, %{answer: 42}}
    assert Conveyor.await(name, "b", 1_000) == {:failed, {:raised, "bad b"}}
    assert Conveyor.info(name) == %{pending: 0, running: 0, waiters: 0, finished: 2}

    {:ok, :queued} = Conveyor.enqueue(name, "c", fn -> :c end)
    assert Conveyor.await(name, "c", 1_000) == {:done, :c}
    Process.exit(q2, :kill)
    _q3 = restarted(name, q2)
    assert Conveyor.status(name, "a") == {:done, %{answer: 42}}
    assert Conveyor.status(name, "c") == {:done, :c}
    assert Conveyor.info(name).finished == 3

    # results of another queue are separate
    other = unique_name()
    {:ok, _} = Conveyor.start_queue(other)
    assert Conveyor.status(other, "a") == :not_found
    assert Conveyor.info(other).finished == 0
    Conveyor.stop_queue(other)
  end

  test "finished ids are still duplicates after a restart", %{name: name} do
    {:ok, q} = Conveyor.start_queue(name)
    {:ok, :queued} = Conveyor.enqueue(name, :once, fn -> :first end)
    assert Conveyor.await(name, :once, 1_000) == {:done, :first}
    Process.exit(q, :kill)
    restarted(name, q)
    assert Conveyor.enqueue(name, :once, fn -> :second end) == {:ok, :duplicate}
    Process.sleep(30)
    assert Conveyor.status(name, :once) == {:done, :first}
  end
end
