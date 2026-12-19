import os

import pytest

from auto_dj.lock import JobRunning, job_lock


def test_second_holder_is_refused(tmp_path):
    lock = tmp_path / "job.lock"
    with job_lock(lock):
        with pytest.raises(JobRunning):
            with job_lock(lock):
                pass


def test_released_after_block(tmp_path):
    lock = tmp_path / "job.lock"
    with job_lock(lock):
        pass
    with job_lock(lock):
        assert lock.read_text().strip() == str(os.getpid())


def test_stale_lock_file_is_taken_over(tmp_path):
    """A killed job leaves the file but no OS lock; the next job takes it."""
    lock = tmp_path / "job.lock"
    lock.write_text("999999\n")
    with job_lock(lock):
        assert lock.read_text().strip() == str(os.getpid())


def test_released_on_error(tmp_path):
    lock = tmp_path / "job.lock"
    with pytest.raises(RuntimeError):
        with job_lock(lock):
            raise RuntimeError("boom")
    with job_lock(lock):
        pass
