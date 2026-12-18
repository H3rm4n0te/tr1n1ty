defmodule Conveyor.Application do
  @moduledoc false
  use Application

  @impl true
  def start(_type, _args) do
    children = [
      # name -> queue pid; the registered value holds the queue's client settings
      {Registry, keys: :unique, name: Conveyor.Registry},
      # owns the results table, so results survive queue restarts
      Conveyor.Store,
      # job processes
      {Task.Supervisor, name: Conveyor.TaskSup},
      # one child per queue (Conveyor.Queue)
      {DynamicSupervisor,
       name: Conveyor.QueueSup, strategy: :one_for_one, max_restarts: 100, max_seconds: 5}
    ]

    Supervisor.start_link(children, strategy: :rest_for_one, name: Conveyor.Supervisor)
  end
end
