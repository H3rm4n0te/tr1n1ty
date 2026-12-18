defmodule Conveyor.Queue do
  @moduledoc """
  One named job queue (a GenServer under `Conveyor.QueueSup`, registered in `Conveyor.Registry`).

  Jobs wait in FIFO order in `pending` and are started as job processes while fewer than
  `max_concurrency` jobs are running. A job's outcome (`{:done, value}` or `{:failed, reason}`)
  is kept in the results table until the queue is stopped. See `Conveyor` for the contracts.
  """
  use GenServer, restart: :temporary

  alias Conveyor.Runner

  @defaults [max_concurrency: 2, call_timeout: 5_000]

  defstruct [
    :name,
    :max_concurrency,
    :results,
    pending: :queue.new(),
    pending_ids: MapSet.new(),
    # task ref => job id
    running: %{},
    # job id => [GenServer.from()]
    waiters: %{}
  ]

  @doc false
  def validate_opts!(opts) do
    opts = Keyword.validate!(opts, @defaults)

    for key <- [:max_concurrency, :call_timeout] do
      value = opts[key]

      unless is_integer(value) and value > 0 do
        raise ArgumentError, "#{key} must be a positive integer, got: #{inspect(value)}"
      end
    end

    opts
  end

  def start_link({name, opts}) do
    opts = validate_opts!(opts)
    value = %{call_timeout: opts[:call_timeout]}
    GenServer.start_link(__MODULE__, {name, opts}, name: {:via, Registry, {Conveyor.Registry, name, value}})
  end

  @impl true
  def init({name, opts}) do
    results = :ets.new(:conveyor_results, [:set, :protected])
    {:ok, %__MODULE__{name: name, max_concurrency: opts[:max_concurrency], results: results}}
  end

  @impl true
  def handle_call({:enqueue, id, fun}, _from, state) do
    if MapSet.member?(state.pending_ids, id) do
      {:reply, {:ok, :duplicate}, state}
    else
      state = %{
        state
        | pending: :queue.in({id, fun}, state.pending),
          pending_ids: MapSet.put(state.pending_ids, id)
      }

      {:reply, {:ok, :queued}, start_jobs(state)}
    end
  end

  def handle_call({:status, id}, _from, state) do
    {:reply, job_status(state, id), state}
  end

  def handle_call({:await, id}, from, state) do
    case job_status(state, id) do
      status when status in [:pending, :running] ->
        waiters = Map.update(state.waiters, id, [from], &[from | &1])
        {:noreply, %{state | waiters: waiters}}

      status ->
        {:reply, status, state}
    end
  end

  def handle_call(:info, _from, state) do
    info = %{
      pending: MapSet.size(state.pending_ids),
      running: map_size(state.running),
      waiters: state.waiters |> Map.values() |> Enum.map(&length/1) |> Enum.sum(),
      finished: :ets.info(state.results, :size)
    }

    {:reply, info, state}
  end

  @impl true
  # A job returned (or raised/threw, see Conveyor.Runner).
  def handle_info({ref, outcome}, state) when is_reference(ref) do
    Process.demonitor(ref, [:flush])

    case Map.pop(state.running, ref) do
      {nil, _running} -> {:noreply, state}
      {id, running} -> {:noreply, finish(%{state | running: running}, id, outcome)}
    end
  end

  # A job process died without sending a result.
  def handle_info({:DOWN, _ref, :process, pid, reason}, state) do
    case Map.pop(state.running, pid) do
      {nil, _running} -> {:noreply, state}
      {id, running} -> {:noreply, finish(%{state | running: running}, id, {:failed, {:exit, reason}})}
    end
  end

  def handle_info(_msg, state), do: {:noreply, state}

  ## internals

  defp job_status(state, id) do
    cond do
      MapSet.member?(state.pending_ids, id) -> :pending
      id in Map.values(state.running) -> :running
      true ->
        case :ets.lookup(state.results, id) do
          [{^id, outcome}] -> outcome
          [] -> :not_found
        end
    end
  end

  defp finish(state, id, outcome) do
    :ets.insert(state.results, {id, outcome})
    {waiting, waiters} = Map.pop(state.waiters, id, [])
    Enum.each(waiting, &GenServer.reply(&1, outcome))
    start_jobs(%{state | waiters: waiters})
  end

  defp start_jobs(state) do
    if map_size(state.running) < state.max_concurrency do
      case :queue.out(state.pending) do
        {{:value, {id, fun}}, pending} ->
          task = Task.Supervisor.async_nolink(Conveyor.TaskSup, fn -> Runner.run(fun) end)

          state = %{
            state
            | pending: pending,
              pending_ids: MapSet.delete(state.pending_ids, id),
              running: Map.put(state.running, task.ref, id)
          }

          start_jobs(state)

        {:empty, _} ->
          state
      end
    else
      state
    end
  end
end
