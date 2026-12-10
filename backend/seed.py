from datetime import date

from .domain import Configuration

PODS = ["Retail CX", "Lifestyle", "Growth", "Delivery Ops", "Specialty"]
PEOPLE = [
    "Aarav Mehta", "Sana Khan", "Riya Nair", "Kabir Shah", "Ishita Rao",
    "Neel Joshi", "Ananya Das", "Arjun Singh", "Meera Menon", "Dev Patel",
    "Tara Sen", "Vihaan Kapoor", "Zoya Ali", "Rohan Bose", "Nisha Iyer",
    "Ira Kulkarni", "Aditya Sethi", "Pooja Pillai", "Samir Jain", "Diya Roy",
    "Kavya Sharma", "Aman Bhat", "Noor Ahmed", "Raghav Sinha", "Naina Verma",
    "Manav Gupta", "Aditi Bansal", "Yash Gill", "Sneha Hegde", "Farah Sheikh",
    "Dhruv Malhotra", "Avni Desai", "Rehan Mirza", "Tanvi Patil", "Ojas Dutta",
]
BRANDS = [
    "Juniper & Loom", "Kindred Kitchen", "Amber Trail", "Mango Thread", "Bare Botanics",
    "Morrow Coffee", "Cloud Cottons", "Nest & Nook", "Copper Kettle", "Bloom Theory",
    "Tandem Active", "Sunday Soil", "Drift & Dune", "Honey Finch", "Lakehouse Goods",
    "True Harvest", "Paper Grove", "Terra Table", "Olive Atlas", "Little Banyan",
    "Northstar Nutrition", "Indigo Cart", "Orbit Outfitters", "Westward Home", "Fieldfare",
]


def seed() -> Configuration:
    pods = [dict(id=f"p{i}", name=name, lead=f"e{i * 7}") for i, name in enumerate(PODS)]
    employees = [
        dict(id=f"e{i}", name=name, pod=f"p{i // 7}", fixed_off=[(i % 7 + i // 7) % 7],
             preferred_off=[5] if i % 5 == 3 else [], works_holidays=i % 9 != 8)
        for i, name in enumerate(PEOPLE)
    ]
    brands, requirements, allocations = [], [], []
    processes = [
        dict(id="cs", name="Customer Support"), dict(id="acc", name="Abandoned Cart"),
        dict(id="ndr", name="Non-Delivery Reports"), dict(id="ret", name="Retention"),
        dict(id="ops", name="Order Operations"),
    ]

    def add(i, process, owners, backups, calendar, block, minimum=1, load=100):
        req = f"b{i}-{process}"
        requirements.append(dict(id=req, brand=f"b{i}", process=process, calendar=calendar,
                                 block=block, minimum=minimum, load=load))
        for role, staff in [("Primary", owners), ("Backup", backups)]:
            for j in staff:
                allocations.append(dict(id=f"{req}-e{j}", employee=f"e{j}", requirement=req, role=role))

    for i, name in enumerate(BRANDS):
        pod = i // 4 if i < 20 else i - 20
        base = pod * 7
        brands.append(dict(id=f"b{i}", name=name, pod=f"p{pod}"))
        if i < 20:
            owner = base + i % 4
            backups = [base + 6, base + 4, base + 5]
            if i == 0:
                backups.append(13)
            calendar = ["always", "no_holidays", "no_sundays_holidays", "no_sundays_holidays"][i % 4]
            add(i, "cs", [owner], backups, calendar, "AM")
            add(i, ["acc", "ret", "ndr", "ops"][i % 4], [owner], backups, "no_sundays_holidays", "PM")
        else:
            second = ["acc", "ndr", "ret", "ops", "ndr"][pod]
            if pod in (0, 2):
                add(i, "cs", [base + 4, base + 5], [base + 6, base + 2, base + 3],
                    "no_sundays_holidays", "AM", minimum=2)
                add(i, second, [base + 6], [base + 4, base + 5], "no_holidays", "PM", load=50)
            else:
                add(i, "cs", [base + 4], [base + 6, base + 5], "always", "AM")
                add(i, second, [base + 5], [base + 6, base + 4], "no_sundays_holidays", "PM", load=50)
    return Configuration(
        pods=pods, brands=brands, employees=employees, processes=processes,
        requirements=requirements, allocations=allocations,
        holidays=[
            dict(id="republic-2027", name="Republic Day", day="2027-01-26"),
            dict(id="christmas-2026", name="Christmas Day", day="2026-12-25"),
        ],
        absences=[
            dict(id="planned-1", employee="e11", start="2027-01-12", end="2027-01-13", kind="Planned leave"),
            dict(id="comp-1", employee="e23", start="2027-01-19", end="2027-01-19", kind="Comp-off"),
        ],
    )


DEMO_MONTH = date(2027, 1, 1)
