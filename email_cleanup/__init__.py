"""Safe, scheduled Gmail inbox cleanup for Revvel Email Organizer."""

from email_cleanup.runner import run_cleanup

__all__ = ["run_cleanup"]
