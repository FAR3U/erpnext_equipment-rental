# Parc de location et immobilisations

Comment suivre chaque objet : le réserver, l'amortir, puis le vendre.

## Deux articles, un objet

| Fiche | À quoi elle sert | Exemple |
| --- | --- | --- |
| **Item** de location | Les devis et les factures de location | `Console QU-16` |
| **Item** d'immobilisation (`Is Fixed Asset`) | L'achat et la vente du bien | `Console QU-16 (immobilisation)` |
| **Asset** | Le bien : prix d'achat, amortissement, valeur nette | un par bien acheté |
| **Rental Unit** | L'objet réel que vous louez, avec son calendrier | `QU16-01` |

**Ne mettez jamais l'article d'immobilisation sur une facture de location** : ERPNext vendrait le bien. Rental
Unit refuse cet article, et une facture qui vend un bien affiche un message.

Le petit matériel passé en charges n'a pas d'Asset : créez seulement ses Rental Unit. Votre expert-comptable vous
dira ce qui doit être immobilisé.

## 1. Préparer ERPNext (une seule fois)

Validez les comptes et les durées avec votre expert-comptable.

1. **Asset Category**, une par type de matériel : compte d'immobilisation (par exemple 2154), compte
   d'amortissement (2815) et dotation (68112), puis le nombre d'amortissements et leur fréquence en mois.
2. **Company** : `Gain/Loss Account on Asset Disposal` et `Asset Depreciation Cost Center`.
3. **Accounts Settings** : cochez `Book Asset Depreciation Entry Automatically` pour que les dotations se passent
   seules.
4. **Accounting Journal** : un journal doit accepter les Journal Entry, sinon les dotations sont refusées.
5. **Location** : au moins un lieu, par exemple `Dépôt`.

## 2. Faire entrer un bien

- **Achat** : facture d'achat avec l'article d'immobilisation. Créez l'Asset, vérifiez la date de mise en service
  et l'amortissement, puis validez-le.
- **Bien déjà possédé** : créez l'Asset avec `Is Existing Asset`, son prix d'achat, l'amortissement déjà passé et
  le nombre d'amortissements déjà passés. ERPNext ne passe aucune écriture pour ce bien : reprenez sa valeur et
  ses amortissements dans l'écriture d'ouverture, sinon les comptes seront faux à la vente.
- **Plusieurs biens** : importez-les avec Data Import, un Asset par objet, en cochant `Submit After Import`.
  Importez ensuite les Rental Unit : un objet dont le code est le nom d'un Asset (`Asset Name`) lui est relié.

Sur l'Asset, cliquez sur **Mettre en location** : un Rental Unit s'ouvre. Choisissez l'article de location et
enregistrez. Le haut de la fiche montre les jours loués, le prix d'achat et la valeur nette.

## 3. Réserver

Sur un devis, une commande ou une facture **enregistré**, cliquez sur **Réserver le matériel** et choisissez le
départ et le retour. Chaque ligne réserve autant d'objets que sa quantité.

- Le message dit ce qui est réservé et ce qui manque. Le reste est quand même réservé.
- Un nouveau clic déplace la réservation ou l'adapte aux quantités : rien n'est réservé deux fois.
- La commande ou la facture reprend la réservation du devis quand vous y cliquez sur le bouton.
- Annuler le document libère les objets. **Réserver ne se fait pas tout seul** : un devis sans clic ne bloque rien.
- Les services et les articles sans Rental Unit ne sont pas suivis.

## 4. Suivre le calendrier

- **Un objet** : bouton **Calendrier** sur son Rental Unit.
- **Tout le parc** : ouvrez Rental Booking. Le filtre Article montre une famille, et la vue Gantt un planning.
- Sur la réservation, **Noter la sortie** puis **Noter le retour**. Un retour en avance libère l'objet aussitôt.
- Panne ou révision : créez un Rental Booking avec l'état `Maintenance`, ou passez l'objet `Hors service`.

## 5. Vendre

1. Annulez ou déplacez ses réservations à venir : la vente est refusée tant qu'il en reste.
2. Sur le Rental Unit, cliquez sur **Vendre**. Complétez le client, le prix et la TVA, puis validez.

ERPNext passe l'amortissement jusqu'au jour de la vente, sort le bien et enregistre l'écart entre le prix et la
valeur nette. L'objet devient `Vendu` et ne peut plus être loué. Annuler la facture le remet en service. Un objet
sans Asset se vend avec une facture ordinaire : passez-le ensuite à `Vendu` à la main.

ERPNext enregistre **une seule ligne de plus ou moins-value**. Le plan comptable français demande le prix de vente
et la valeur nette sur deux comptes (757 et 657) : prévenez votre expert-comptable à chaque vente.
