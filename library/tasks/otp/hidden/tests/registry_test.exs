defmodule RegistryTest do
  use Conveyor.HiddenCase, async: false

  test "calls to an unknown queue return {:error, :no_queue}", %{name: name} do
    assert Conveyor.whereis(name) == nil
    assert Conveyor.enqueue(name, :a, fn -> :a end) == {:error, :no_queue}
    assert Conveyor.status(name, :a) == {:error, :no_queue}
    assert Conveyor.await(name, :a, 100) == {:error, :no_queue}
    assert Conveyor.info(name) == {:error, :no_queue}
    assert Conveyor.stop_queue(name) == {:error, :no_queue}
  end

  test "calls racing with a queue crash never raise or exit" do
    :rand.seed(:exsss, {11, 22, 33})

    for round <- 1..12 do
      name = {:race, round, System.unique_integer([:positive])}
      {:ok, q} = Conveyor.start_queue(name, max_concurrency: 2)
      me = self()

      callers =
        for c <- 1..16 do
          kinds = for _ <- 1..40, do: Enum.random([:status, :info, :enqueue, :await])

          spawn_monitor(fn ->
            results =
              for {kind, i} <- Enum.with_index(kinds) do
                id = {c, i}

                r =
                  case kind do
                    :status -> Conveyor.status(name, id)
                    :info -> Conveyor.info(name)
                    :enqueue -> Conveyor.enqueue(name, id, fn -> id end)
                    :await -> Conveyor.await(name, {c, max(i - 1, 0)}, 200)
                  end

                {kind, r}
              end

            send(me, {:results, self(), results})
          end)
        end

      Process.sleep(rem(round, 3))
      Process.exit(q, :kill)

      for {pid, ref} <- callers do
        assert_receive {:DOWN, ^ref, :process, ^pid, reason}, 5_000
        assert reason == :normal, "a caller crashed: #{inspect(reason)}"
        assert_received {:results, ^pid, results}

        for {kind, r} <- results do
          assert allowed?(kind, r), "unexpected #{kind} result: #{inspect(r)}"
        end
      end

      try do
        Conveyor.stop_queue(name)
      catch
        _, _ -> :ok
      end
    end
  end

  defp allowed?(_, {:error, :no_queue}), do: true
  defp allowed?(:status, r), do: r in [:pending, :running, :not_found] or match?({:done, _}, r)
  defp allowed?(:info, r), do: is_map(r) and Map.has_key?(r, :running)
  defp allowed?(:enqueue, r), do: r in [{:ok, :queued}, {:ok, :duplicate}]
  defp allowed?(:await, r), do: r in [:not_found, {:error, :timeout}] or match?({:done, _}, r)
end
