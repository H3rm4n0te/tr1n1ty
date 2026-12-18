defmodule Conveyor.Runner do
  @moduledoc false
  # Runs a job function inside the job process and turns its result into an outcome.
  # Exits (exit/1, a kill, a crashing linked process) are NOT caught here: they end the job
  # process, and the queue sees them as a :DOWN message.

  @spec run((-> term())) :: {:done, term()} | {:failed, term()}
  def run(fun) do
    {:done, fun.()}
  rescue
    e -> {:failed, {:raised, Exception.message(e)}}
  catch
    :throw, value -> {:failed, {:thrown, value}}
  end
end
