defmodule Billing.Money do
  @moduledoc "Formatting of money amounts for invoices and statements."

  @doc """
  Formats an amount of integer cents with two decimals, a comma as thousands separator and the
  currency code: `format(123450, "EUR")` returns `"1,234.50 EUR"`, `format(-5, "EUR")` returns
  `"-0.05 EUR"`.
  """
  def format(cents, currency) when is_integer(cents) do
    sign = if cents < 0, do: "-", else: ""
    abs_cents = abs(cents)
    whole = div(abs_cents, 100)
    frac = rem(abs_cents, 100)
    "#{sign}#{group(Integer.to_string(whole))}.#{String.pad_leading(Integer.to_string(frac), 2, "0")} #{currency}"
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
