import asyncio
import os

from librus_synergia import Librus, parse_grade_value


async def main():
    login = os.environ["LIBRUS_LOGIN"]
    password = os.environ["LIBRUS_PASSWORD"]

    print(login, password) 
    
    async with Librus(login, password) as librus:
        student = await librus.me()
        subjects = await librus.subjects()
        grades = await librus.grades()

        print(f"Uczeń: {student}")

        for grade in grades:
            subject = subjects.get(grade.subject_id, "Nieznany przedmiot")
            numeric = parse_grade_value(grade.value)

            print(
                f"{subject}: {grade.value} "
                f"(wartość: {numeric})"
            )


asyncio.run(main())
