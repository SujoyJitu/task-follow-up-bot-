"""Short, editable English messages sent by the bot."""

from datetime import datetime, timezone

FRIENDLY_HELP = "I can help with task updates. Try: @bot how is the landing page task going?"
BUSY_NO_MATCH = "AI is busy right now and I could not find a matching task. Please try again in a minute."
GENERIC_ERROR = "Sorry, something went wrong (ref {ref})."
WHICH_TASK = "Which task do you mean?\n{options}\nAnswer with @bot 1 (or another number) in the same thread."
NO_OPEN_QUESTION = "There is no open task question in this thread."
NO_OPEN_TASKS = "I could not find any open tasks to choose from."
NO_TASK_MATCH = "I could not find a task like '{hint}' in the list."
ALREADY_ASKED = "I already asked {name} {minutes} minutes ago and am waiting for a reply."
NO_ASSIGNEE = "I could not ask for an update because this task has no assignees."
SLACK_USER_NOT_FOUND = "I could not find a Slack user for {name} ({email})."
DM_SEND_FAILED = "I could not send a DM to {name} ({error_code})."
ASSIGNEE_ACK = "Thanks for the update on {task_name}. I have passed it to the person who asked."
NO_PENDING_FOLLOWUP = "I do not have a pending task update request for you."
NO_PENDING_FOLLOWUPS = "No pending follow-ups."
AWAITING_CONFIRMATION = "{name} sent an update and is confirming it."
UPDATE_PROMPT = "Please send your progress (percent or a short description) and when you expect to submit."
CONFIRM_BODY = "I read your update as:\n{summary}\n\nUpdate ClickUp?"
CONFIRM_REJECTED = "Okay, nothing was changed. Please send the update again."
CONFIRM_DONE = "Done, ClickUp is updated."
CONFIRM_EXPIRED = "This confirmation expired."
CLICKUP_FAILED = "ClickUp could not be updated. Please try confirming again."
BOSS_UPDATED = "{name} updated '{task}': {progress}, expects to submit {eta}. ClickUp comment added. {optional}"
BOSS_UNCONFIRMED = '{name} replied about \'{task}\' but did not confirm: "{raw}". ClickUp was not updated.'

REMINDER_GENTLE = (
    "Hi {name}, a gentle reminder: {asker} is waiting for an update on '{task}'. "
    "I first asked {elapsed} ago. Please reply with your progress so far and expected submit time."
)
REMINDER_FIRMER = (
    "Hi {name}, {asker} is still waiting for your update on '{task}' (first asked {elapsed} ago). "
    "Please reply with your progress so far and expected submit time."
)
REMINDER_FINAL = (
    "Hi {name}, final reminder: {asker} is still waiting for your update on '{task}' "
    "(first asked {elapsed} ago). Please reply with your progress so far and expected submit time."
)


def elapsed_text(started_at: str, now: datetime) -> str:
    """Format elapsed time as a short human-readable duration."""
    started = datetime.fromisoformat(started_at)
    if started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    minutes = max(0, int((now.astimezone(timezone.utc) - started.astimezone(timezone.utc)).total_seconds() // 60))
    if minutes < 1:
        return "less than a minute"
    if minutes < 60:
        return f"{minutes} minute{'s' if minutes != 1 else ''}"
    hours, remainder = divmod(minutes, 60)
    if hours < 24:
        result = f"{hours} hour{'s' if hours != 1 else ''}"
        return f"{result} {remainder} minutes" if remainder else result
    days, remainder_hours = divmod(hours, 24)
    result = f"{days} day{'s' if days != 1 else ''}"
    return f"{result} {remainder_hours} hours" if remainder_hours else result


def reminder_assignee(
    reminder_number: int, name: str, asker: str, task_name: str, elapsed: str
) -> str:
    """Build the reminder tone selected by its sequence number."""
    template = REMINDER_GENTLE if reminder_number == 1 else (
        REMINDER_FIRMER if reminder_number == 2 else REMINDER_FINAL
    )
    return template.format(name=name, asker=asker, task=task_name, elapsed=elapsed)


def escalation_message(assignee: str, task_name: str, count: int, elapsed: str) -> str:
    """Build a concise escalation notice for the boss thread."""
    return (
        f"{assignee} has not replied about '{task_name}' after {count} reminders "
        f"(first asked {elapsed} ago)."
    )


def still_waiting(assignee: str, task_name: str, elapsed: str, reminder_count: int) -> str:
    """Describe an existing pending request to the boss."""
    return (
        f"Still waiting for {assignee} on '{task_name}' (asked {elapsed} ago, "
        f"{reminder_count} reminders sent)."
    )


def pending_followups(lines: list[str]) -> str:
    """Format a boss's pending follow-up list."""
    return "\n".join(lines) if lines else NO_PENDING_FOLLOWUPS


def ask_assignee(name: str, asker: str, task_name: str, status: str, due: str | None) -> str:
    """Build the assignee DM request."""
    due_text = due or "none"
    return (
        f"Hi {name}, {asker} asked for an update on '{task_name}' "
        f"(status: {status}, due: {due_text}). Please reply here with: "
        "1) your progress so far (percent or a short description), "
        "2) when you expect to submit."
    )


def asked_in_thread(names: str, task_name: str) -> str:
    """Confirm an update request in the boss thread."""
    return f"I asked {names} for an update on '{task_name}'. I will let you know when they reply."


def relay_reply(name: str, task_name: str, reply: str) -> str:
    """Format an assignee reply for the boss."""
    return (
        f"{name} replied about '{task_name}':\n> {reply}\n"
        "ClickUp has not been updated yet."
    )
