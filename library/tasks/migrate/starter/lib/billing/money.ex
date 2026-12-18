defmodule Billing.Money do
  @moduledoc "Formatting of money amounts for invoices and statements."

  @doc """
  Formats an amount with two decimals, a comma as thousands separator and the currency code:
  `format(1234.5, "EUR")` returns `"1,234.50 EUR"`.
  """
  def format(amount, currency) do
    whole = trunc(amount)
    frac = round(abs(amount - whole) * 100)
    "#{group(Integer.to_string(whole))}.#{String.pad_leading(Integer.to_string(frac), 2, "0")} #{currency}"
  end

  defp group(digits) do
    digits
    |> String.reverse()
    |> String.graphemes()
    |> Enum.chunk_every(3)
    |> Enum.map_join(",", &Enum.join/1)
    |> String.reverse()
  end
end
