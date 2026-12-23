# equipment_rental

Equipment rental for [ERPNext](https://github.com/frappe/erpnext) v15: prices that depend on the number of
days, a calendar for each object, print formats with rental columns, and a catalog for a website. The screens and documents are in French.

> **Status: in development.** Every change is tested on a new ERPNext v15 site. Try it on a test site first.

## What it does

- **Rental prices** on quotations, sales orders and sales invoices: one-day price x a coefficient for the
  number of days. A half day after the first day is free: 2.5 days cost the same as 2. Less than one day is
  possible, in proportion, with a message. Services are charged for every day, half days included. When a
  draft is saved, outdated prices are corrected and prices typed by hand are kept, with a message.
- **One-day prices** are normal ERPNext item prices, in the price list "Standard Renting".
- **Days for the whole document**: one field on quotations and invoices fills in the days of every line.
- **Equipment discount**: one percentage applied to every line except services.
- **Calendar of each object**: a *Rental Unit* is one physical object, and its bookings are in a calendar. A
  button on the quotation, order or invoice books what is free and says what is missing. An object is never
  booked twice.
- **Fixed assets**: a Rental Unit can point to an ERPNext Asset, which is depreciated as usual while it is
  rented, and can be sold at the end. See the [guide in French](docs/parc-et-immobilisations.md).
- **Print formats**: `Devis Location`, `Facture Location` and `Facture Location Compacte`.
- **Catalog**: choose what a website can show, with or without the price, and read it through
  `equipment_rental.catalog.get_catalog`. The format is described in `equipment_rental/catalog.py`.

Booking is a choice: a document that is not booked with the button does not block anything.

## Installation

[erpnext_france](https://github.com/scopen-coop/erpnext_france) is needed: the print formats use its fields
(SIRET, legal form, capital, SWIFT).

```bash
bench get-app https://github.com/scopen-coop/erpnext_france --branch version-15
bench get-app https://github.com/FAR3U/erpnext_equipment-rental --branch develop
bench --site <site> install-app erpnext_france equipment_rental
```

## Setup

The app adds 10 fields to ERPNext, on the quotations, orders and invoices only. Everything else is in
**Rental Settings**, filled with an example at the installation:

| Setting | Use |
| --- | --- |
| Rental price list | Holds the one-day price of each item. Choose it on the quotations too |
| Coefficients | Only the days where the pace changes: values in between are calculated |
| Extra day | Added for each day after the last line |
| Services | Item groups charged for every day, without coefficient |
| Consumables and sales | Item groups printed in their own part. Their price follows the days too: keep 1 day |

The coefficients of the example:

| From day | Coefficient | Formula up to the next line |
| --- | --- | --- |
| 1 | 1 | 1 + 0.5 × (days − 1) |
| 5 | 3 | 3 + 0.25 × (days − 5) |
| 16 | 5.75 | 5.75 + 0.2 × (days − 16) |
| 19 | 6.35 | 6.35 + 0.15 × (days − 19) |
| 30 | 8 | 8 × days / 30 |

With a one-day price of 100: 3 days cost 200, 5 days cost 300, 30 days cost 800 and 60 days cost 1600. The
settings also have a line for day 360 (coefficient 96), which gives the last formula. After it, each extra day
adds 0.267.

Company details on the documents come from the Company record and its default Bank Account. Reload the page
after changing the settings.

## With e_invoicing

[e_invoicing](https://github.com/FAR3U/erpnext_e-invoicing) is optional, but needed to sell a depreciated asset:
it fixes a bug of erpnext_france that blocks the invoice. To make the Factur-X from a rental
invoice, choose the print format `Facture Location` in Factur-X Settings.

## Development

Code style is checked with [pre-commit](https://pre-commit.com/#installation): run `pre-commit install` in the
app folder. Tests: `bench --site <test-site> run-tests --app equipment_rental`. Some of them need Node.
GitHub runs them on a new site with a French company at each push.

## License

GNU General Public License v3, see `LICENSE`.
