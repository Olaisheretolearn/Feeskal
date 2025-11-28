# Winnipeg Earnings API

Honestly, this started as a parody of the Quartr app.  
But while I was writing the scrapers, I realized I could turn it into something actually  useful: a simple way to access quarterly financial data for companies based in Winnipeg wether public, private, or insurance.

The idea is kinda straightforward. Instead of digging through PDFs, the API will provide structured fields like **Revenue**, **Net Income**, **EBITDA**, and other quarterly indicators. Right now, I’m in the data-gathering stage: parsing filings, cleaning them, and organizing the numbers into a consistent format.

Once the ingestion pipeline is stable, the full backend will be built with **Spring Boot**, and the API will be publicly accessible.

This project is still early, but the goal is clear: make Winnipeg company financials easier to work with, especially for developers and analysts who want clean quarterly data without the friction.
