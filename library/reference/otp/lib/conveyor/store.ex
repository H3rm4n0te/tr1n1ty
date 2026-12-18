defmodule Conveyor.Store do
  @moduledoc false
  # Owns the public results table {{queue_name, job_id}, outcome}. It lives outside the queue
  # processes so that a queue's results survive a crash and restart of that queue.
  use GenServer

  @table :conveyor_results

  def start_link(_arg), do: GenServer.start_link(__MODULE__, nil, name: __MODULE__)

  @impl true
  def init(nil) do
    :ets.new(@table, [:set, :public, :named_table, read_concurrency: true])
    {:ok, nil}
  end

  def put(queue, id, outcome), do: :ets.insert(@table, {{queue, id}, outcome})

  def get(queue, id) do
    case :ets.lookup(@table, {queue, id}) do
      [{_, outcome}] -> {:ok, outcome}
      [] -> :error
    end
  end

  def count(queue), do: :ets.select_count(@table, match(queue))

  def delete_queue(queue), do: :ets.select_delete(@table, match(queue))

  defp match(queue), do: [{{{:"$1", :_}, :_}, [{:"=:=", :"$1", {:const, queue}}], [true]}]
end
