defmodule Conveyor.TestHelpers do
  @moduledoc false
  import ExUnit.Assertions

  def unique_name, do: {:queue, System.unique_integer([:positive])}

  @doc "A job that reports `{:started, id, pid}` to `owner`, then blocks until it receives `:go`."
  def blocking_job(owner, id) do
    fn ->
      send(owner, {:started, id, self()})

      receive do
        :go -> {:released, id}
      end
    end
  end

  @doc "Waits for the `{:started, id, pid}` message of a blocking job; returns the job pid."
  def wait_started(id, timeout \\ 1_000) do
    receive do
      {:started, ^id, pid} -> pid
    after
      timeout -> flunk("job #{inspect(id)} did not start within #{timeout} ms")
    end
  end

  def refute_started(id, timeout \\ 50) do
    receive do
      {:started, ^id, _pid} -> flunk("job #{inspect(id)} started but should not have")
    after
      timeout -> :ok
    end
  end

  @doc "Polls `fun` every 5 ms until it returns a truthy value; fails after `timeout` ms."
  def eventually(fun, timeout \\ 1_000) do
    deadline = System.monotonic_time(:millisecond) + timeout
    do_eventually(fun, deadline)
  end

  defp do_eventually(fun, deadline) do
    case fun.() do
      result when result not in [nil, false] ->
        result

      _ ->
        if System.monotonic_time(:millisecond) > deadline do
          flunk("condition not reached in time")
        else
          Process.sleep(5)
          do_eventually(fun, deadline)
        end
    end
  end
end

ExUnit.start(capture_log: true)
