import os
from pathlib import Path
from datetime import date, timedelta

from dotenv import load_dotenv
from mcp.server.mcpserver import MCPServer
from librus_synergia import Librus

load_dotenv(Path(__file__).with_name(".env"))

mcp = MCPServer("librus")


def parse_date(value):
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError):
        return None



@mcp.tool()
async def list_grades() -> str:
    """Pobiera oceny z Librus Synergia, rozdzielając bieżące,
    klasyfikacyjne i proponowane. Uwzględnia wagi kategorii."""

    async with Librus(
        os.environ["LIBRUS_LOGIN"],
        os.environ["LIBRUS_PASSWORD"]
    ) as librus:
        student = await librus.me()
        subjects = await librus.subjects()
        grades = await librus.grades()
        categories = await librus.grade_categories()

    sections = {
        "Oceny bieżące": [],
        "Oceny śródroczne": [],
        "Oceny roczne": [],
        "Proponowane oceny śródroczne": [],
        "Proponowane oceny roczne": [],
    }

    for grade in grades:
        if grade.is_final:
            section = "Oceny roczne"
        elif grade.is_semester:
            section = "Oceny śródroczne"
        elif grade.is_final_proposition:
            section = "Proponowane oceny roczne"
        elif grade.is_semester_proposition:
            section = "Proponowane oceny śródroczne"
        else:
            section = "Oceny bieżące"

        subject = subjects.get(
            grade.subject_id, "Nieznany przedmiot"
        )

        category = categories.get(grade.category_id)
        category_name = category.name if category else "Brak kategorii"

        if section == "Oceny bieżące":
            weight = category.weight if category else "brak danych"
            counts = (
                "tak" if category and category.count_to_average
                else "nie" if category
                else "brak danych"
            )
            details = (
                f"Kategoria: {category_name} | "
                f"Waga: {weight} | "
                f"Wliczana do średniej: {counts}"
            )
        else:
            details = f"Kategoria: {category_name}"

        date_label = grade.add_date or "brak daty"
        semester_label = (
            f" | Semestr: {grade.semester}"
            if grade.semester is not None else ""
        )

        line = (
            f"{subject}: {grade.value} | "
            f"Data: {date_label}{semester_label}\n"
            f"  {details}"
        )

        if grade.comments:
            line += "\n  Komentarz: " + "; ".join(grade.comments)

        sections[section].append(line)

    result = [
        f"Uczeń: {student}",
        f"Liczba wszystkich wpisów: {len(grades)}",
        ""
    ]

    for section, items in sections.items():
        if not items:
            continue

        result.append(f"=== {section} ({len(items)}) ===")
        result.extend(items)
        result.append("")

    return "\n".join(result)


@mcp.tool()
async def get_school_events(start_date: str, end_date: str) -> str:
    """
    Pobiera sprawdziany, kartkówki, wydarzenia i zadania domowe
    z Librus Synergia w podanym zakresie dat.

    Daty należy podawać w formacie YYYY-MM-DD.
    Zakres obejmuje obie daty graniczne.
    """

    start = parse_date(start_date)
    end = parse_date(end_date)

    if not start or not end:
        return "Błąd: daty muszą mieć format YYYY-MM-DD."

    if start > end:
        return "Błąd: data początkowa jest późniejsza niż końcowa."

    async with Librus(
        os.environ["LIBRUS_LOGIN"],
        os.environ["LIBRUS_PASSWORD"]
    ) as librus:
        agenda = await librus.agenda()
        categories = await librus.agenda_categories()
        subjects = await librus.subjects()
        homework = await librus.homework()

    events = []

    for item in agenda:
        event_date = parse_date(item.date)

        if not event_date or not start <= event_date <= end:
            continue

        events.append({
            "date": event_date,
            "time": item.time_from or "",
            "type": categories.get(item.category_id, "Wydarzenie"),
            "subject": subjects.get(item.subject_id, ""),
            "content": item.content,
            "source": "agenda"
        })

    for item in homework:
        due = parse_date(item.due_date)

        # Bez terminu oddania używamy daty zadania,
        # ale wyraźnie oznaczamy brak terminu.
        if due:
            relevant_date = due
            deadline_label = ""
        else:
            relevant_date = parse_date(item.date)
            deadline_label = " (brak terminu oddania)"

        if not relevant_date or not start <= relevant_date <= end:
            continue

        events.append({
            "date": relevant_date,
            "time": "",
            "type": "Zadanie domowe" + deadline_label,
            "subject": "",
            "content": f"{item.topic}\n{item.text}".strip(),
            "source": "homework"
        })

    events.sort(key=lambda x: (x["date"], x["time"]))

    if not events:
        return (
            f"Brak zaplanowanych wydarzeń i zadań domowych "
            f"w okresie {start_date} – {end_date}."
        )

    result = [
        f"PLAN SZKOLNY: {start_date} – {end_date}",
        f"Liczba pozycji: {len(events)}",
        ""
    ]

    for event in events:
        result.append(event["date"].strftime("%A, %d.%m.%Y"))

        if event["time"]:
            result.append(f"Godzina: {event['time']}")

        result.append(f"Typ: {event['type']}")

        if event["subject"]:
            result.append(f"Przedmiot: {event['subject']}")

        result.append(f"Treść: {event['content']}")
        result.append("")

    return "\n".join(result)




@mcp.tool()
async def get_timetable(week_of: str = "") -> str:
    """
    Pobiera plan lekcji na tydzień z Librus Synergia.
    Opcjonalnie przyjmuje datę w formacie YYYY-MM-DD.
    Bez daty pobiera bieżący tydzień.
    """

    start = parse_date(week_of) if week_of else date.today()

    if not start:
        return "Błąd: data musi mieć format YYYY-MM-DD."

    monday = start - timedelta(days=start.weekday())

    async with Librus(
        os.environ["LIBRUS_LOGIN"],
        os.environ["LIBRUS_PASSWORD"]
    ) as librus:
        timetable = await librus.timetable(week_of=monday)
        subjects = await librus.subjects()
        teachers = await librus.teachers()

    if not timetable:
        return f"Brak lekcji w tygodniu rozpoczynającym się {monday}."

    weekdays = [
        "Poniedziałek", "Wtorek", "Środa",
        "Czwartek", "Piątek", "Sobota", "Niedziela"
    ]

    result = [
        f"PLAN LEKCJI: {monday.strftime('%d.%m.%Y')} – "
        f"{(monday + timedelta(days=6)).strftime('%d.%m.%Y')}",
        ""
    ]

    for day, lessons in sorted(timetable.items()):
        result.append(
            f"{weekdays[day.weekday()]} {day.strftime('%d.%m.%Y')}:"
        )

        for lesson in lessons:
            subject = subjects.get(
                lesson.subject_id,
                f"Nieznany przedmiot (ID: {lesson.subject_id})"
            )
            teacher = teachers.get(
                lesson.teacher_id,
                f"Nieznany nauczyciel (ID: {lesson.teacher_id})"
            )

            result.append(
                f"  {lesson}"
                f" | Przedmiot: {subject}"
                f" | Nauczyciel: {teacher}"
            )

        result.append("")

    return "\n".join(result)


@mcp.tool()
async def search_messages(
    sender: str = "",
    topic: str = "",
    query: str = "",
    limit: int = 50,
    mailbox: str = "inbox"
) -> str:
    """
    Wyszukuje wiadomości Librusa po nadawcy, temacie lub treści podglądu.
    Nie otwiera wiadomości i nie zmienia statusu przeczytania.
    """
    async with Librus(
        os.environ["LIBRUS_LOGIN"],
        os.environ["LIBRUS_PASSWORD"]
    ) as librus:
        messages = await librus.messages(mailbox, limit=limit)

    matches = []

    for msg in messages:
        if sender and sender.casefold() not in msg.sender_name.casefold():
            continue
        if topic and topic.casefold() not in msg.topic.casefold():
            continue
        if query and query.casefold() not in (
            msg.topic + " " + msg.content
        ).casefold():
            continue
        matches.append(msg)

    if not matches:
        return f"Nie znaleziono pasujących wiadomości w skrzynce {mailbox}."

    result = [f"Znaleziono wiadomości: {len(matches)}", ""]

    for msg in matches:
        result.extend([
            f"ID: {msg.id}",
            f"Nadawca: {msg.sender_name}",
            f"Temat: {msg.topic}",
            f"Data: {msg.send_date}",
            f"Przeczytana: {'tak' if msg.read_date else 'nie'}",
            f"Załącznik: {'tak' if msg.has_attachment else 'nie'}",
            f"Podgląd: {msg.content}",
            f"Skrzynka: {msg.mailbox}",
            "-" * 40
        ])

    return "\n".join(result)


@mcp.tool()
async def get_message_details(
    message_id: str,
    mailbox: str = "inbox"
) -> str:
    """
    Pobiera pełną treść wiadomości Librusa.
    Dla wiadomości wysłanych pokazuje odbiorców i status przeczytania.
    Pobranie wiadomości oznacza ją jako przeczytaną w Librusie.
    """

    async with Librus(
        os.environ["LIBRUS_LOGIN"],
        os.environ["LIBRUS_PASSWORD"]
    ) as librus:
        msg = await librus.message(message_id, mailbox)

    if not msg:
        return "Nie znaleziono wiadomości."

    result = [
        f"Nadawca: {msg.sender_name}",
        f"Temat: {msg.topic}",
        f"Data: {msg.send_date}",
        "",
        "TREŚĆ:",
        msg.content
    ]

    if mailbox == "outbox":
        result.extend(["", "STATUS ODBIORCÓW:"])

        if not msg.receivers:
            result.append("Brak dostępnych danych o odbiorcach.")

        for receiver in msg.receivers:
            status = (
                f"Przeczytano: {receiver.read_date}"
                if receiver.read_date
                else "Nieprzeczytana (brak daty odczytu)"
            )

            result.append(f"- {receiver.name}")
            if receiver.group:
                result.append(f"  Grupa: {receiver.group}")
            result.append(f"  Status: {status}")

    if msg.attachments:
        result.extend(["", "ZAŁĄCZNIKI:"])
        for attachment in msg.attachments:
            result.append(
                f"- {attachment.filename or attachment.id}"
            )

    return "\n".join(result)


if __name__ == "__main__":
    mcp.run(transport="stdio")
