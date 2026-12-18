defmodule Conveyor.MixProject do
  use Mix.Project

  def project do
    [
      app: :conveyor,
      version: "0.3.0",
      elixir: "~> 1.18",
      start_permanent: Mix.env() == :prod,
      deps: []
    ]
  end

  def application do
    [
      extra_applications: [:logger],
      mod: {Conveyor.Application, []}
    ]
  end
end
