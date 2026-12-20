# UPI spending by merchant category (India)

One CSV per month, named YYYY-MM.csv, with columns: category, volume_mn, value_cr
(volume in millions of transactions, value in rupees crore).

Source: NPCI "UPI Ecosystem Statistics" (https://www.npci.org.in/what-we-do/upi/upi-ecosystem-statistics),
merchant category table. NPCI's page is built in JavaScript and has no public API, so copy the
month's table into a new CSV here (Excel: paste, then Save As CSV). Each file you add becomes
one more month of history in the dashboard.

2025-07.csv: July 2025, top 29 categories, NPCI figures as reported by OfficeChai on 11 Aug 2025
(https://officechai.com/stories/heres-how-india-spends-money-on-upi-as-per-npci-data).
Note: real-money online gaming was banned in India in August 2025, so "Digital goods: games" will
look different in later months.
