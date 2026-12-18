defmodule Conveyor do
  @moduledoc """
  Conveyor: named in-memory job queues.

  A job is a zero-arity function identified by an `id` (any term) that is unique per queue.
  Each queue runs at most `max_concurrency` jobs at the same time, starting them in the order
  they were enqueued. A job's outcome is:

    * `{:done, value}`             - the function returned `value`
    * `{:failed, {:raised, msg}}`  - it raised an exception with message `msg`
    * `{:failed, {:thrown, value}}` - it threw `value`
    * `{:failed, {:exit, reason}}` - its process exited with `reason` (`exit/1`, killed, ...)

  The full contract (including restarts and draining) is in TASK.md.
  """

  alias Conveyor.Queue

  @type name :: term()
  @type id :: term()
  @type outcome :: {:done, term()} | {:failed, term()}

  @doc """
  Starts a queue. Options: `:max_concurrency` (default 2), `:call_timeout` in ms (default 5000),
  the timeout of the client calls below. Returns `{:error, :already_started}` if the name is taken.
  """
  @spec start_queue(name(), keyword()) :: {:ok, pid()} | {:error, :already_started}
  def start_queue(name, opts \\ []) do
    opts = Queue.validate_opts!(opts)

    case DynamicSupervisor.start_child(Conveyor.QueueSup, {Queue, {name, opts}}) do
      {:ok, pid} -> {:ok, pid}
      {:error, {:already_started, _pid}} -> {:error, :already_started}
      {:error, reason} -> {:error, reason}
    end
  end

  @doc "Stops a queue for good. Its running jobs are killed and its results are forgotten."
  @spec stop_queue(name()) :: :ok | {:error, :no_queue}
  def stop_queue(name) do
    case lookup(name) do
      nil ->
        {:error, :no_queue}

      {pid, _value} ->
        case DynamicSupervisor.terminate_child(Conveyor.QueueSup, pid) do
          :ok ->
            Conveyor.Store.delete_queue(name)
            :ok

          {:error, :not_found} ->
            {:error, :no_queue}
        end
    end
  end

  @doc "The pid of the queue process, or nil."
  @spec whereis(name()) :: pid() | nil
  def whereis(name) do
    case lookup(name) do
      {pid, _} -> pid
      nil -> nil
    end
  end

  @doc """
  Adds a job. Returns `{:ok, :queued}`, or `{:ok, :duplicate}` if the queue already knows this id
  (the job is then NOT run again). On a call timeout the call is retried once.
  """
  @spec enqueue(name(), id(), (-> term())) ::
          {:ok, :queued | :duplicate} | {:error, :no_queue | :draining | :timeout}
  def enqueue(name, id, fun) when is_function(fun, 0) do
    call(name, {:enqueue, id, fun}, 1)
  end

  @doc "`:pending`, `:running`, the outcome of a finished job, or `:not_found`."
  @spec status(name(), id()) :: :pending | :running | outcome() | :not_found | {:error, atom()}
  def status(name, id), do: call(name, {:status, id}, 0)

  @doc """
  Waits up to `timeout` ms (or `:infinity`) for a job to finish and returns its outcome,
  `:not_found` for an unknown id, or `{:error, :timeout}`.
  """
  @spec await(name(), id(), timeout()) :: outcome() | :not_found | {:error, atom()}
  def await(name, id, timeout \\ 5_000) do
    case lookup(name) do
      nil ->
        {:error, :no_queue}

      {pid, %{call_timeout: call_timeout}} ->
        # the queue itself answers {:error, :timeout} after `timeout`; the client timeout is a backstop
        client_timeout = if timeout == :infinity, do: :infinity, else: timeout + call_timeout
        do_call(pid, {:await, id, timeout}, client_timeout, 0)
    end
  end

  @doc "Counters: `%{pending: n, running: n, waiters: n, finished: n}`."
  @spec info(name()) :: map() | {:error, atom()}
  def info(name), do: call(name, :info, 0)

  @doc "Graceful shutdown with a deadline. See TASK.md."
  @spec drain(name(), non_neg_integer()) ::
          {:ok, map()} | {:timeout, map()} | {:error, :no_queue | :draining}
  def drain(name, timeout_ms) when is_integer(timeout_ms) and timeout_ms >= 0 do
    case lookup(name) do
      nil ->
        {:error, :no_queue}

      {pid, %{call_timeout: call_timeout}} ->
        mref = Process.monitor(pid)

        case do_call(pid, {:drain, timeout_ms}, timeout_ms + call_timeout, 0) do
          {:error, _} = error ->
            Process.demonitor(mref, [:flush])
            error

          result ->
            # the queue replies just before it exits: wait for the exit
            receive do
              {:DOWN, ^mref, :process, _, _} -> result
            end
        end
    end
  end

  defp lookup(name) do
    case Registry.lookup(Conveyor.Registry, name) do
      [{pid, value}] -> {pid, value}
      [] -> nil
    end
  end

  defp call(name, msg, retries) do
    case lookup(name) do
      nil -> {:error, :no_queue}
      {pid, %{call_timeout: timeout}} -> do_call(pid, msg, timeout, retries)
    end
  end

  defp do_call(pid, msg, timeout, retries) do
    GenServer.call(pid, msg, timeout)
  catch
    :exit, {:timeout, _} when retries > 0 -> do_call(pid, msg, timeout, retries - 1)
    :exit, {:timeout, _} -> {:error, :timeout}
    # the queue is not running (any more): it died before or during the call
    :exit, _ -> {:error, :no_queue}
  end
end
