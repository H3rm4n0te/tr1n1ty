import Config

config :billing, ecto_repos: [Billing.Repo]

# The connection settings are read at runtime, see config/runtime.exs.
config :billing, Billing.Repo,
  migration_timestamps: [type: :naive_datetime],
  # tests drop and recreate the schema many times: do not cache prepared statements
  prepare: :unnamed,
  pool_size: 10,
  queue_target: 5_000,
  queue_interval: 10_000

config :logger, level: :warning
