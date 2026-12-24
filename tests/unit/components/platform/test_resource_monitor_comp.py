"""Tests for resource_monitor_comp.py."""

from __future__ import annotations

import subprocess
from collections import namedtuple
from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.platform.resource_monitor_comp import (
    check_nvidia_gpu_capability,
    get_available_ram_mb,
    get_cpu_cores,
    get_vram_by_pid_mb,
    get_vram_usage_mb,
    is_cpu_busy,
    reset_capability_cache,
    reset_telemetry_cache,
)


@pytest.fixture(autouse=True)
def reset_caches():
    """Reset caches before each test."""
    reset_capability_cache()
    reset_telemetry_cache()
    yield
    reset_capability_cache()
    reset_telemetry_cache()


class TestCheckNvidiaGpuCapability:
    """Tests for check_nvidia_gpu_capability()."""

    @pytest.mark.spec("20261221-073411-a-process-is-gpu-capable-only-if-nvidia-smi-answers-within-5-seconds")
    @pytest.mark.proves("A process is GPU-capable only if nvidia-smi runs and answers")
    def test_returns_true_when_nvidia_smi_succeeds(self):
        """GPU is capable when nvidia-smi returns GPU name."""
        mock_result = MagicMock()
        mock_result.stdout = "NVIDIA GeForce RTX 3090\n"
        mock_result.returncode = 0

        with patch("subprocess.run", return_value=mock_result):
            result = check_nvidia_gpu_capability()

        assert result is True

    @pytest.mark.spec("20261221-073411-a-process-is-gpu-capable-only-if-nvidia-smi-answers-within-5-seconds")
    @pytest.mark.proves("a missing binary, timeout or failed call means not capable")
    def test_returns_false_when_nvidia_smi_not_found(self):
        """GPU not capable when nvidia-smi binary is missing."""
        with patch("subprocess.run", side_effect=FileNotFoundError):
            result = check_nvidia_gpu_capability()

        assert result is False

    @pytest.mark.spec("20261221-073411-a-process-is-gpu-capable-only-if-nvidia-smi-answers-within-5-seconds")
    @pytest.mark.proves("a missing binary, timeout or failed call means not capable")
    def test_returns_false_when_nvidia_smi_times_out(self):
        """GPU not capable when nvidia-smi times out (driver wedged)."""
        with patch("subprocess.run", side_effect=subprocess.TimeoutExpired("nvidia-smi", 5)):
            result = check_nvidia_gpu_capability()

        assert result is False

    @pytest.mark.spec("20261221-073411-a-process-is-gpu-capable-only-if-nvidia-smi-answers-within-5-seconds")
    @pytest.mark.proves("a missing binary, timeout or failed call means not capable")
    def test_returns_false_when_nvidia_smi_fails(self):
        """GPU not capable when nvidia-smi returns error."""
        with patch(
            "subprocess.run",
            side_effect=subprocess.CalledProcessError(1, "nvidia-smi", stderr="NVML error"),
        ):
            result = check_nvidia_gpu_capability()

        assert result is False

    @pytest.mark.spec("20261221-073411-a-process-is-gpu-capable-only-if-nvidia-smi-answers-within-5-seconds")
    @pytest.mark.proves("checked once and cached")
    def test_caches_result(self):
        """Result is cached after first call."""
        mock_result = MagicMock()
        mock_result.stdout = "NVIDIA GeForce RTX 3090\n"

        with patch("subprocess.run", return_value=mock_result) as mock_run:
            result1 = check_nvidia_gpu_capability()
            result2 = check_nvidia_gpu_capability()

        assert result1 is True
        assert result2 is True
        # Should only be called once due to caching
        assert mock_run.call_count == 1


_VRAM = "20261221-073411-vram-telemetry-sums-all-gpus-and-reports-zero-with-an-error-string-on-fa"
_RAM = "20261223-201016-free-ram-is-the-smaller-of-what-the-host-and-the-container-have-left-wit"


class TestGetVramUsageMb:
    """Tests for get_vram_usage_mb()."""

    @pytest.mark.spec(_VRAM)
    @pytest.mark.proves("Memory and load are read for the GPU the models load on")
    def test_reads_the_first_gpu_only(self):
        """Models load on the first GPU, so the second one's memory is not room."""
        with patch("subprocess.run", return_value=MagicMock(stdout="8192, 24576, 37\n0, 12288, 0\n")):
            result = get_vram_usage_mb()

        assert result == {"used_mb": 8192, "total_mb": 24576, "busy_percent": 37, "error": None}

    @pytest.mark.spec(_VRAM)
    @pytest.mark.parametrize(("chosen", "asked_for"), [("1,0", ["--id=1"]), ("GPU-ab12", ["--id=GPU-ab12"]), ("", [])])
    @pytest.mark.proves(
        "the first one CUDA_VISIBLE_DEVICES names, or the first one nvidia-smi lists when it names none"
    )
    def test_reads_the_gpu_that_cuda_is_told_to_use(self, monkeypatch, chosen, asked_for):
        """nvidia-smi itself ignores CUDA_VISIBLE_DEVICES and would list the wrong GPU first."""
        monkeypatch.setenv("CUDA_VISIBLE_DEVICES", chosen)
        with patch("subprocess.run", return_value=MagicMock(stdout="1, 2, 3\n")) as run:
            get_vram_usage_mb()

        assert [part for part in run.call_args.args[0] if part.startswith("--id")] == asked_for

    @pytest.mark.spec(_VRAM)
    @pytest.mark.parametrize(
        "run",
        [
            {"side_effect": subprocess.TimeoutExpired("nvidia-smi", 5)},
            {"side_effect": FileNotFoundError("nvidia-smi")},
            {"return_value": MagicMock(stdout="")},
        ],
    )
    @pytest.mark.proves("A failed reading gives zeros with an error string and is not treated as free room.")
    def test_a_failed_reading_gives_zeros_and_an_error(self, run):
        with patch("subprocess.run", **run):
            result = get_vram_usage_mb()

        assert (result["used_mb"], result["total_mb"]) == (0, 0)
        assert result["error"]


class TestGetVramByPidMb:
    """Tests for get_vram_by_pid_mb()."""

    @pytest.mark.spec(_VRAM)
    @pytest.mark.proves("GPU memory per process is read by PID")
    def test_adds_up_what_each_process_holds(self):
        """A process on two GPUs has two lines; a line without a number is left out."""
        with patch("subprocess.run", return_value=MagicMock(stdout="1234, 4096\n5678, 8192\n1234, 4\n9, [N/A]\n")):
            assert get_vram_by_pid_mb() == {1234: 4100, 5678: 8192}

    @pytest.mark.spec(_VRAM)
    @pytest.mark.parametrize(
        "run", [{"return_value": MagicMock(stdout="")}, {"side_effect": subprocess.CalledProcessError(1, "nvidia-smi")}]
    )
    @pytest.mark.proves("a driver that lists no processes in a container gives an empty list")
    def test_is_empty_when_nothing_is_listed(self, run):
        with patch("subprocess.run", **run):
            assert get_vram_by_pid_mb() == {}


_MODULE = "nomarr.components.platform.resource_monitor_comp"
_MB = 1024 * 1024


def _cgroup(tmp_path, files: dict[str, str]):
    for name, content in files.items():
        file = tmp_path / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content)
    return patch(f"{_MODULE}.Path", side_effect=lambda path: tmp_path / path.removeprefix("/sys/fs/cgroup").strip("/"))


class TestGetAvailableRamMb:
    """Tests for get_available_ram_mb()."""

    @pytest.mark.spec(_RAM)
    @pytest.mark.parametrize(
        ("host_mb", "files", "available_mb"),
        [
            # 8,000 MB allowed, 7,900 in use, 6,600 of that file cache the kernel gives back: 6,700 left.
            (
                20_000,
                {
                    "memory.max": str(8000 * _MB),
                    "memory.current": str(7900 * _MB),
                    "memory.stat": f"anon {1300 * _MB}\ninactive_file {6600 * _MB}\nactive_file 5\n",
                },
                6700,
            ),
            # The host has less left than the container may use.
            (
                500,
                {
                    "memory.max": str(8000 * _MB),
                    "memory.current": str(1000 * _MB),
                    "memory.stat": "inactive_file 0\n",
                },
                500,
            ),
            (20_000, {"memory.max": "max\n"}, 20_000),
            (20_000, {}, 20_000),
            (
                20_000,
                {
                    "memory/memory.limit_in_bytes": str(4000 * _MB),
                    "memory/memory.usage_in_bytes": str(3000 * _MB),
                    "memory/memory.stat": f"inactive_file 1\ntotal_inactive_file {1000 * _MB}\n",
                },
                2000,
            ),
        ],
        ids=["file cache is free", "host is shorter", "no limit", "no cgroup", "cgroup v1"],
    )
    @pytest.mark.proves(
        "The container's figure is its memory limit minus its use, without the inactive file cache the kernel gives back on demand."
    )
    def test_is_what_host_and_container_both_still_have(self, tmp_path, host_mb, files, available_mb):
        with (
            _cgroup(tmp_path, files),
            patch(f"{_MODULE}.psutil.virtual_memory", return_value=MagicMock(available=host_mb * _MB)),
        ):
            assert get_available_ram_mb() == available_mb


@pytest.mark.spec("20261223-201016-the-number-of-analysis-workers-is-as-many-as-fit-into-free-ram-gpu-memor")
@pytest.mark.parametrize(
    ("quota", "cores"), [("400000 100000", 4), ("50000 100000", 1), ("max 100000", 16), (None, 16)]
)
@pytest.mark.proves("there are enough CPU cores for each")
def test_cpu_cores_are_those_the_container_may_use(tmp_path, quota, cores):
    with (
        _cgroup(tmp_path, {} if quota is None else {"cpu.max": quota}),
        patch(f"{_MODULE}.os.process_cpu_count", return_value=16),
    ):
        assert get_cpu_cores() == cores


@pytest.mark.spec("20261223-201016-while-songs-are-analysed-the-pool-is-checked-regularly-and-changes-by-on")
@pytest.mark.parametrize(
    ("times", "busy"),
    [
        ({"user": 80, "system": 15, "idle": 5}, True),
        ({"user": 60, "system": 20, "idle": 20}, False),
        ({"user": 10, "nice": 85, "idle": 5}, False),
        ({"user": 10, "iowait": 85, "idle": 5}, False),
        ({"user": 0, "idle": 0}, False),
    ],
    ids=["saturated", "room left", "low-priority work", "waiting for disks", "first reading"],
)
@pytest.mark.proves(
    "A worker is added only when every worker is running and busy and neither the GPU nor the CPU is already saturated; one is removed only when memory is really short."
)
def test_only_work_that_does_not_give_way_makes_the_cpu_busy(times, busy):
    use = namedtuple("use", times)(**times)
    with patch("nomarr.components.platform.resource_monitor_comp.psutil.cpu_times_percent", return_value=use):
        assert is_cpu_busy() is busy
