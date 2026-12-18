import Config

# The database is reached over a unix socket only (no TCP). scripts/test.sh starts a
# throwaway PostgreSQL cluster and sets these variables.
config :billing, Billing.Repo,
  socket_dir: System.get_env("BILLING_DB_SOCKET_DIR", "/tmp"),
  port: String.to_integer(System.get_env("BILLING_DB_PORT", "54329")),
  username: System.get_env("BILLING_DB_USER", "postgres"),
  database: System.get_env("BILLING_DB_NAME", "billing")
