defmodule Conveyor.Queue do
  @moduledoc """
  One named job queue (a GenServer under `Conveyor.QueueSup`, registered in `Conveyor.Registry`).

  Jobs wait in FIFO order in `pending` and are started as job processes while fewer than
  `max_concurrency` jobs are running. A job's outcome (`{:done, value}` or `{:failed, reason}`)
  is kept in the results table until the queue is stopped. See `Conveyor` for the contracts.
  """
  use GenServer, restart: :transient

  alias Conveyor.{Runner, Store}

  @defaults [max_concurrency: 2, call_timeout: 5_000]

  defstruct [
    :name,
    :max_concurrency,
    # per-queue Task.Supervisor, linked: if the queue dies, its jobs die with it
    :sup,
    # nil, or %{from: from, timer: ref, done: n, failed: n} while draining
    :drain,
    pending: :queue.new(),
    pending_ids: MapSet.new(),
    # task ref => {job id, job pid}
    running: %{},
    # job id => task ref
    running_ids: %{},
    # caller monitor ref => {job id, from, timer ref | nil}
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
    Process.flag(:trap_exit, true)
    {:ok, sup} = Task.Supervisor.start_link()
    {:ok, %__MODULE__{name: name, max_concurrency: opts[:max_concurrency], sup: sup}}
  end

  @impl true
  def handle_call({:enqueue, _id, _fun}, _from, %{drain: drain} = state) when drain != nil do
    {:reply, {:error, :draining}, state}
  end

  def handle_call({:enqueue, id, fun}, _from, state) do
    if known?(state, id) do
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

  def handle_call({:await, id, timeout}, {caller, _} = from, state) do
    case job_status(state, id) do
      status when status in [:pending, :running] ->
        mref = Process.monitor(caller)
        timer = if timeout == :infinity, do: nil, else: Process.send_after(self(), {:await_timeout, mref}, timeout)
        {:noreply, %{state | waiters: Map.put(state.waiters, mref, {id, from, timer})}}

      status ->
        {:reply, status, state}
    end
  end

  def handle_call(:info, _from, state) do
    info = %{
      pending: MapSet.size(state.pending_ids),
      running: map_size(state.running),
      waiters: map_size(state.waiters),
      finished: Store.count(state.name)
    }

    {:reply, info, state}
  end

  def handle_call({:drain, _timeout}, _from, %{drain: drain} = state) when drain != nil do
    {:reply, {:error, :draining}, state}
  end

  def handle_call({:drain, timeout}, from, state) do
    timer = Process.send_after(self(), :drain_deadline, timeout)
    check_drain(%{state | drain: %{from: from, timer: timer, done: 0, failed: 0}})
  end

  @impl true
  # A job returned (or raised/threw, see Conveyor.Runner).
  def handle_info({ref, outcome}, state) when is_reference(ref) and is_map_key(state.running, ref) do
    Process.demonitor(ref, [:flush])
    check_drain(finish(state, ref, outcome))
  end

  def handle_info({:DOWN, ref, :process, _pid, reason}, state) do
    cond do
      # a job process died without sending a result
      is_map_key(state.running, ref) ->
        check_drain(finish(state, ref, {:failed, {:exit, reason}}))

      # a caller blocked in await/3 died
      is_map_key(state.waiters, ref) ->
        {{_id, _from, timer}, waiters} = Map.pop(state.waiters, ref)
        cancel_timer(timer)
        {:noreply, %{state | waiters: waiters}}

      true ->
        {:noreply, state}
    end
  end

  def handle_info({:await_timeout, mref}, state) do
    case Map.pop(state.waiters, mref) do
      {nil, _} ->
        {:noreply, state}

      {{_id, from, _timer}, waiters} ->
        Process.demonitor(mref, [:flush])
        GenServer.reply(from, {:error, :timeout})
        {:noreply, %{state | waiters: waiters}}
    end
  end

  def handle_info(:drain_deadline, %{drain: drain} = state) when drain != nil do
    killed = state.running |> Map.values() |> Enum.map(&elem(&1, 0)) |> Enum.sort()
    dropped = state.pending_ids |> MapSet.to_list() |> Enum.sort()
    state = stop_jobs(state)

    for {mref, {_id, from, timer}} <- state.waiters do
      Process.demonitor(mref, [:flush])
      cancel_timer(timer)
      GenServer.reply(from, {:failed, :drain_timeout})
    end

    Store.delete_queue(state.name)
    summary = %{done: drain.done, failed: drain.failed, killed: killed, dropped: dropped}
    GenServer.reply(drain.from, {:timeout, summary})
    {:stop, :normal, %{state | waiters: %{}, running: %{}, running_ids: %{}}}
  end

  def handle_info({:EXIT, sup, reason}, %{sup: sup} = state) do
    {:stop, reason, %{state | sup: nil}}
  end

  def handle_info(_msg, state), do: {:noreply, state}

  @impl true
  def terminate(_reason, state) do
    stop_jobs(state)
    :ok
  end

  ## internals

  defp known?(state, id) do
    MapSet.member?(state.pending_ids, id) or is_map_key(state.running_ids, id) or
      Store.get(state.name, id) != :error
  end

  defp job_status(state, id) do
    cond do
      MapSet.member?(state.pending_ids, id) ->
        :pending

      is_map_key(state.running_ids, id) ->
        :running

      true ->
        case Store.get(state.name, id) do
          {:ok, outcome} -> outcome
          :error -> :not_found
        end
    end
  end

  defp finish(state, ref, outcome) do
    {{id, _pid}, running} = Map.pop(state.running, ref)
    Store.put(state.name, id, outcome)

    {mine, others} = Enum.split_with(state.waiters, fn {_mref, {wid, _, _}} -> wid == id end)

    for {mref, {_id, from, timer}} <- mine do
      Process.demonitor(mref, [:flush])
      cancel_timer(timer)
      GenServer.reply(from, outcome)
    end

    drain =
      case {state.drain, outcome} do
        {nil, _} -> nil
        {d, {:done, _}} -> %{d | done: d.done + 1}
        {d, {:failed, _}} -> %{d | failed: d.failed + 1}
      end

    start_jobs(%{
      state
      | running: running,
        running_ids: Map.delete(state.running_ids, id),
        waiters: Map.new(others),
        drain: drain
    })
  end

  defp start_jobs(state) do
    if map_size(state.running) < state.max_concurrency do
      case :queue.out(state.pending) do
        {{:value, {id, fun}}, pending} ->
          task = Task.Supervisor.async_nolink(state.sup, fn -> Runner.run(fun) end)

          start_jobs(%{
            state
            | pending: pending,
              pending_ids: MapSet.delete(state.pending_ids, id),
              running: Map.put(state.running, task.ref, {id, task.pid}),
              running_ids: Map.put(state.running_ids, id, task.ref)
          })

        {:empty, _} ->
          state
      end
    else
      state
    end
  end

  # Drain finished normally?
  defp check_drain(%{drain: nil} = state), do: {:noreply, state}

  defp check_drain(%{drain: drain} = state) do
    if map_size(state.running) == 0 and MapSet.size(state.pending_ids) == 0 do
      cancel_timer(drain.timer)
      Store.delete_queue(state.name)
      GenServer.reply(drain.from, {:ok, %{done: drain.done, failed: drain.failed}})
      {:stop, :normal, state}
    else
      {:noreply, state}
    end
  end

  # Kills every job process and waits until they are gone.
  defp stop_jobs(%{sup: nil} = state), do: state

  defp stop_jobs(%{sup: sup} = state) do
    Process.unlink(sup)
    ref = Process.monitor(sup)
    Process.exit(sup, :shutdown)

    receive do
      {:DOWN, ^ref, :process, _, _} -> :ok
    end

    %{state | sup: nil}
  end

  defp cancel_timer(nil), do: :ok
  defp cancel_timer(timer), do: Process.cancel_timer(timer)
end
