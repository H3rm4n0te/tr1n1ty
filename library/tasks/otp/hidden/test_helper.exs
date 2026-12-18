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

defmodule Conveyor.HiddenCase do
  @moduledoc false
  use ExUnit.CaseTemplate

  using do
    quote do
      import Conveyor.TestHelpers
      @moduletag timeout: 15_000
    end
  end

  setup do
    {:ok, _} = Application.ensure_all_started(:conveyor)
    name = Conveyor.TestHelpers.unique_name()

    on_exit(fn ->
      try do
        Conveyor.stop_queue(name)
      catch
        _, _ -> :ok
      end
    end)

    %{name: name}
  end
end

defmodule GradeFormatter do
  @moduledoc false
  use GenServer

  @impl true
  def init(opts), do: {:ok, opts}

  @impl true
  def handle_cast({:test_finished, %ExUnit.Test{} = test}, state) do
    status =
      case test.state do
        nil -> "pass"
        {:failed, _} -> "fail"
        {:invalid, _} -> "fail"
        _ -> "skip"
      end

    name = test.name |> to_string() |> String.replace_prefix("test ", "")

    if path = System.get_env("GRADE_OUT") do
      File.write!(path, "#{inspect(test.module)}\t#{name}\t#{status}\n", [:append])
    end

    {:noreply, state}
  end

  def handle_cast(_event, state), do: {:noreply, state}
end

ExUnit.start(capture_log: true, formatters: [ExUnit.CLIFormatter, GradeFormatter])
