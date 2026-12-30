"""Run the voice coach without recording telemetry."""

from acc_coach.console_session import run_console

if __name__ == "__main__":
    run_console(record=False)
