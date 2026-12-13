"""Asiakas-API:n vastausmallit.

Pydantic-mallit määrittävät, mitä tietoja API palauttaa
frontendille ja varmistavat tietojen oikeat tyypit.
"""

from datetime import date, datetime

from pydantic import BaseModel


class CustomerSummary(BaseModel):
    """Asiakashaun perustiedot ilman tarpeettomia lisätietoja."""

    customer_id: str
    organisation_name: str
    support_email: str
    site: str


class CustomerSearchResponse(BaseModel):
    """Hakutulokset palautetaan listana ja niiden lukumääränä."""

    # Yhtenäinen rakenne helpottaa hakutulosten käsittelyä frontendissä.
    # Jos asiakkaita ei löydy, items on tyhjä lista.
    items: list[CustomerSummary]
    count: int


class CustomerLaptop(BaseModel):
    """Asiakkaalle rekisteröidyn kannettavan tiedot."""

    device_id: str
    manufacturer: str
    model: str
    serial_number: str
    operating_system: str
    site: str
    status: str


class CustomerAgreement(BaseModel):
    """Asiakkaan tukisopimuksen metatiedot."""

    # Voimassaolo lasketaan päivämääristä palvelukerroksessa.
    # PDF-sisältö haetaan erillisellä endpointilla, jotta
    # asiakastietojen JSON-vastaus pysyy kevyenä.
    agreement_id: str
    title: str
    support_plan: str
    valid_from: date
    valid_until: date
    status: str


class CustomerTicket(BaseModel):
    """Asiakkaan tukitiketin tiedot."""

    ticket_id: str

    # Kaikki tukipyynnöt eivät liity tiettyyn laitteeseen,
    # joten device_id voi olla None.
    device_id: str | None

    opened_at: datetime
    title: str
    description: str
    status: str

    # Keskeneräisellä tiketillä ei välttämättä ole ratkaisua.
    resolution: str | None


class CustomerDetails(CustomerSummary):
    """Asiakkaan perustiedot ja kaikki siihen liittyvät tietueet."""

    # Perii CustomerSummary-luokan kentät, jotta samoja
    # asiakastietoja ei tarvitse määritellä uudelleen.
    #
    # Erilliset listat mahdollistavat laitteiden, sopimusten
    # ja tikettien näyttämisen omissa osioissaan frontendissä.
    laptops: list[CustomerLaptop]
    agreements: list[CustomerAgreement]
    tickets: list[CustomerTicket]