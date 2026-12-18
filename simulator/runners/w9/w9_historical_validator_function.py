def validate_archive(folder, run, plan, sim=None):
    folder = Path(folder).resolve()
    directory = ROOT / run["scenario_id"]

    assert folder.parent == (directory / "results").resolve()
    assert folder.is_dir() and not folder.is_symlink()
    assert not any(path.is_symlink() for path in folder.rglob("*"))

    status = read_json(folder / "headless_status.json")
    settings = read_json(folder / "run_settings.json")
    charging = read_json(folder / "charging_port_stats.json")

    summaries = csv_rows(folder / "run_summary.csv")
    vehicles = csv_rows(folder / "vehicle_results.csv")
    requests = csv_rows(folder / "canonical_requests.csv")

    assert status["status"] == "completed"
    assert str(status["run_id"]) == folder.name
    assert len(summaries) == 1
    assert len(vehicles) == 12
    assert len(requests) == EXPECTED_REQUESTS

    seed = run["trial_seed"]
    trial = run["trial_index"]
    algorithm = run["algorithm"]

    assert str(settings["algorithm"]).lower() == algorithm
    assert int(settings["trial_index"]) == trial
    assert plan["trial_seeds"][trial] == seed

    for record in (settings, status):
        if record.get("trial_seed") is not None:
            assert int(record["trial_seed"]) == seed

    assert all(int(v["trial_seed"]) == seed for v in vehicles)

    source = settings["backend_source"]
    manifest = read_json(MANIFEST)
    expected_app = manifest["original_source_sha256"]["app.py"]

    assert source["sha256"] == expected_app

    snapshot_name = source["snapshot_filename"]
    assert Path(snapshot_name).name == snapshot_name
    assert sha(folder / snapshot_name) == expected_app

    cfg = settings["scenario_config"]

    assert int(cfg["vehicles"]) == 12
    assert int(cfg["requests"]) == EXPECTED_REQUESTS
    assert list(cfg["initial_soc_range"]) == [EXPECTED_SOC, EXPECTED_SOC]

    design = plan["designs"][run["design_id"]]
    expected_ports = design["ports"]

    portmap = {
        str(site): int(count)
        for site, count in charging[
            "research_charger_ports"
        ].items()
    }

    assert portmap == expected_ports
    assert sum(portmap.values()) == sum(expected_ports.values())
    assert 6 <= sum(portmap.values()) <= 12

    home_counts = Counter(
        v["home_depot_id"] for v in vehicles
    )

    assert home_counts == Counter(dict(zip(design["sites"], design["fleet"])))

    if sim is not None:
        ok, reason = sim._research_validate_charging_port_report(
            charging, settings, folder.name
        )
        assert ok, f"Charging validation failed: {reason}"

    summary = summaries[0]

    assert summary["reserve_policy_id"] == (
        "hard_floor_aux_shutdown_v4"
    )
    assert int(summary["corrected_output_schema_version"]) == 3
    assert number(summary["pickup_wait_incomplete_count"]) == 0

    assert len({v["vehicle_id"] for v in vehicles}) == 12

    reserve = 1800.0
    energy_totals = [0.0, 0.0, 0.0]
    shutdowns = recoveries = at_end = 0

    for vehicle in vehicles:
        assert vehicle["reserve_policy_id"] == (
            "hard_floor_aux_shutdown_v4"
        )
        assert int(
            vehicle["corrected_output_schema_version"]
        ) == 3

        minimum = number(vehicle["minimum_SOC_Wh"])
        final = number(vehicle["final_SOC_Wh"])

        assert minimum >= reserve - 1e-5
        assert final >= reserve - 1e-5
        assert minimum <= final + 1e-5

        energy = [
            number(vehicle[field])
            for field in (
                "parked_load_requested_Wh",
                "parked_load_served_Wh",
                "parked_load_shed_Wh",
            )
        ]

        assert min(energy) >= -1e-6
        assert abs(energy[0] - energy[1] - energy[2]) <= 1e-4

        for i in range(3):
            energy_totals[i] += energy[i]

        shutdowns += int(
            vehicle["low_energy_shutdown_events"]
        )
        recoveries += int(
            vehicle["low_energy_recovery_events"]
        )
        at_end += int(
            vehicle["low_energy_shutdown_at_end"]
        )

    for field, total in zip(
        (
            "total_parked_load_requested_Wh",
            "total_parked_load_served_Wh",
            "total_parked_load_shed_Wh",
        ),
        energy_totals,
    ):
        assert abs(number(summary[field]) - total) <= 1e-3

    assert int(
        summary["total_low_energy_shutdown_events"]
    ) == shutdowns

    assert int(
        summary["total_low_energy_recovery_events"]
    ) == recoveries

    assert int(
        summary["vehicles_in_low_energy_shutdown_at_end"]
    ) == at_end

    completed = int(status["completed_requests"])
    assert 0 <= completed <= EXPECTED_REQUESTS

    waiting = number(
        summary["mean_deadline_limited_pickup_wait_s"]
    )
    assert 0 <= waiting <= 480.000001

    queue = math.fsum(
        number(
            charging["charging_queue_statistics"][
                "queued_vehicle_seconds"
            ][site]
        )
        for site in design["sites"]
    )
    assert queue >= 0

    return {
        "scenario_id": run["scenario_id"],
        "design_id": run["design_id"],
        "trial_index": trial,
        "trial_seed": seed,
        "algorithm": algorithm,
        "run_id": folder.name,
        "results_dir": str(folder),
        "canonical_sha256": sha(
            folder / "canonical_requests.csv"
        ),
        "completed_requests": completed,
        "unserved_requests": EXPECTED_REQUESTS - completed,
        "waiting_s": waiting,
        "queued_vehicle_seconds": queue,
        "parked_load_shed_Wh": energy_totals[2],
        "shutdown_events": shutdowns,
        "recovery_events": recoveries,
        "shutdown_at_end": at_end,
    }
