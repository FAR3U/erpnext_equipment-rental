# equipment_rental

Equipment rental for [ERPNext](https://github.com/frappe/erpnext) v15: prices that depend on the number of
days, print formats with rental columns, and a catalog for a website. The screens and documents are in French.

> **Status: in development.** The code is tested with a simulated Frappe only. Try it on a test site first.

## What it does

- **Rental prices** on quotations, sales orders and sales invoices: one-day price x a coefficient for the
  number of days. A half day after the first day is free: 2.5 days cost the same as 2. Less than one day is possible, in
  proportion, with a message. Services are charged
  for every day, half days included. When a draft is saved, outdated
  prices are corrected and prices typed by hand are kept, with a message.
- **One-day prices** are normal ERPNext item prices, in the price list "Standard Renting".
- **Equipment discount**: one percentage applied to every line except services.
- **Print formats**: `Devis Location`, `Facture Location` and `Facture Location Compacte`.
- **Catalog**: choose what a website can show, with or without the price, and read it through
  `equipment_rental.catalog.get_catalog`. The format is described in `equipment_rental/catalog.py`.

It only prices the rental. It does not check the availability of the equipment or book it.

## Installation

[erpnext_france](https://github.com/scopen-coop/erpnext_france) is needed: the print formats use its fields
(SIRET, legal form, capital, SWIFT).

```bash
bench get-app https://github.com/scopen-coop/erpnext_france --branch version-15
bench get-app <url of this repository>
bench --site <site> install-app erpnext_france equipment_rental
```

## Setup

The app adds 8 fields to ERPNext, on the quotations, orders and invoices only. Everything else is in
**Rental Settings**, filled with an example at the installation:

| Setting | Use |
| --- | --- |
| Rental price list | Holds the one-day price of each item. Choose it on the quotations too |
| Coefficients | Only the days where the pace changes: values in between are calculated |
| Extra day | Added for each day after the last line |
| Services | Item groups charged for every day, without coefficient |
| Consumables and sales | Item groups printed in their own part. Their price follows the days too: keep 1 day |

The example, with a one-day price of 100: 3 days cost 200, 5 days cost 300 and 30 days cost 800.

Company details on the documents come from the Company record and its default Bank Account. Reload the page
after changing the settings.

## With e_invoicing

[e_invoicing](https://github.com/FAR3U/erpnext_e-invoicing) is optional. To make the Factur-X from a rental
invoice, choose the print format `Facture Location` in Factur-X Settings.

## Development

Code style is checked with [pre-commit](https://pre-commit.com/#installation): run `pre-commit install` in the
app folder. Tests: `bench --site <test-site> run-tests --app equipment_rental`. Some of them need Node.

## License

GNU General Public License v3, see `LICENSE`.
