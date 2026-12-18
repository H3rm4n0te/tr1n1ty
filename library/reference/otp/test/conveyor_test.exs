defmodule ConveyorTest do
  use ExUnit.Case, async: false
  import Conveyor.TestHelpers

  @moduletag timeout: 10_000

  setup do
    name = unique_name()
    on_exit(fn -> if pid = Conveyor.whereis(name), do: Process.exit(pid, :kill) end)
    %{name: name}
  end

  test "runs a job and returns its value", %{name: name} do
    assert {:ok, pid} = Conveyor.start_queue(name)
    assert Conveyor.whereis(name) == pid
    assert {:ok, :queued} = Conveyor.enqueue(name, :a, fn -> 1 + 1 end)
    assert Conveyor.await(name, :a) == {:done, 2}
    assert Conveyor.status(name, :a) == {:done, 2}
  end

  test "start_queue twice", %{name: name} do
    assert {:ok, _} = Conveyor.start_queue(name)
    assert Conveyor.start_queue(name) == {:error, :already_started}
  end

  test "raise and throw become failures", %{name: name} do
    {:ok, _} = Conveyor.start_queue(name)
    {:ok, :queued} = Conveyor.enqueue(name, "r", fn -> raise "boom" end)
    {:ok, :queued} = Conveyor.enqueue(name, "t", fn -> throw(:ball) end)
    assert Conveyor.await(name, "r") == {:failed, {:raised, "boom"}}
    assert Conveyor.await(name, "t") == {:failed, {:thrown, :ball}}
  end

  test "unknown ids", %{name: name} do
    {:ok, _} = Conveyor.start_queue(name)
    assert Conveyor.status(name, :nope) == :not_found
    assert Conveyor.await(name, :nope, 100) == :not_found
  end

  test "pending, running, max_concurrency and FIFO start order", %{name: name} do
    {:ok, _} = Conveyor.start_queue(name, max_concurrency: 2)
    me = self()
    for id <- 1..4, do: {:ok, :queued} = Conveyor.enqueue(name, id, blocking_job(me, id))

    p1 = wait_started(1)
    p2 = wait_started(2)
    refute_started(3)
    assert Conveyor.status(name, 1) == :running
    assert Conveyor.status(name, 3) == :pending
    assert Conveyor.info(name) == %{pending: 2, running: 2, waiters: 0, finished: 0}

    send(p2, :go)
    p3 = wait_started(3)
    refute_started(4)
    assert Conveyor.await(name, 2) == {:done, {:released, 2}}

    for p <- [p1, p3], do: send(p, :go)
    p4 = wait_started(4)
    send(p4, :go)
    for id <- 1..4, do: assert(Conveyor.await(name, id) == {:done, {:released, id}})
    assert Conveyor.info(name) == %{pending: 0, running: 0, waiters: 0, finished: 4}
  end

  test "a pending id is a duplicate", %{name: name} do
    {:ok, _} = Conveyor.start_queue(name, max_concurrency: 1)
    me = self()
    {:ok, :queued} = Conveyor.enqueue(name, :first, blocking_job(me, :first))
    p = wait_started(:first)
    {:ok, :queued} = Conveyor.enqueue(name, :second, fn -> :one end)
    assert Conveyor.enqueue(name, :second, fn -> :two end) == {:ok, :duplicate}
    send(p, :go)
    assert Conveyor.await(name, :second) == {:done, :one}
  end

  test "await with a timeout", %{name: name} do
    {:ok, _} = Conveyor.start_queue(name)
    me = self()
    {:ok, :queued} = Conveyor.enqueue(name, :slow, blocking_job(me, :slow))
    p = wait_started(:slow)
    assert Conveyor.await(name, :slow, 50) == {:error, :timeout}
    send(p, :go)
    assert Conveyor.await(name, :slow, 1_000) == {:done, {:released, :slow}}
  end
end
