"""Creates data/sample_KA51_database.xlsx (FICTIONAL people - replace with your own data)."""
from pathlib import Path
import pandas as pd

rows = [
 ("KA51AB1234","Ravi Kumar","Maruti Suzuki","Swift VXi","Hatchback","Petrol","White","2019-03-14","2029-03-13"),
 ("KA51MG4821","Anitha Rao","Hyundai","Creta SX","SUV","Diesel","Grey","2021-07-02","2026-07-01"),
 ("KA51EH7305","Mohammed Irfan","Honda","Activa 6G","Scooter","Petrol","Red","2022-01-20","2027-01-19"),
 ("KA51HK9012","Priya Shetty","Tata","Nexon EV","SUV","Electric","Blue","2023-05-11","2028-05-10"),
 ("KA51JB5566","Suresh Gowda","Toyota","Innova Crysta","MUV","Diesel","Silver","2020-09-30","2025-09-29"),
 ("KA51MM2468","Deepa Nair","Kia","Seltos HTX","SUV","Petrol","Black","2022-11-08","2027-11-07"),
 ("KA51AC1357","Arjun Reddy","Royal Enfield","Classic 350","Motorcycle","Petrol","Green","2018-06-25","2028-06-24"),
 ("KA51EN8080","Kavya Hegde","Maruti Suzuki","Baleno Zeta","Hatchback","Petrol","Orange","2021-02-17","2026-02-16"),
 ("KA51HJ3141","Naveen Patil","Mahindra","XUV700","SUV","Diesel","White","2023-10-03","2028-10-02"),
 ("KA51AD9999","Sneha Iyer","TVS","Jupiter","Scooter","Petrol","Grey","2020-12-12","2025-12-11"),
 ("KA51MK1111","Rahul Desai","Hyundai","i20 Asta","Hatchback","Petrol","Blue","2022-04-21","2027-04-20"),
 ("KA51EP6070","Lakshmi Narayan","Tata","Tiago","Hatchback","CNG","White","2019-08-09","2029-08-08"),
 ("KA53AB1001","Imran Pasha","Skoda","Slavia","Sedan","Petrol","Red","2023-01-15","2028-01-14"),
 ("KA05MN4545","Meera Joshi","Honda","City","Sedan","Petrol","Silver","2017-05-05","2027-05-04"),
 ("KA01HA7788","Vikram Singh","BMW","3 Series","Sedan","Diesel","Black","2021-12-01","2026-11-30"),
]
cols = ["Registration Number","Owner Name","Vehicle Make","Vehicle Model","Vehicle Class",
        "Fuel Type","Colour","Registration Date","Insurance Valid Till"]
df = pd.DataFrame(rows, columns=cols)
df.insert(1, "RTO", df["Registration Number"].str[:4].map({"KA51":"Electronic City","KA53":"K.R. Puram","KA05":"Jayanagar","KA01":"Koramangala"}))
out = Path(__file__).parent / "data" / "sample_KA51_database.xlsx"
df.to_excel(out, index=False)
print("wrote", out)
