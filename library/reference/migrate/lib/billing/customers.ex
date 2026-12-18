defmodule Billing.Customers do
  @moduledoc "Customers."
  alias Billing.{Customer, Repo}

  def get_customer!(id), do: Repo.get!(Customer, id)

  def create_customer(attrs) do
    %Customer{}
    |> Customer.changeset(attrs)
    |> Repo.insert()
  end
end
