-- Vehicle facts come from RDW open data (retrieved 2026-12-31). People, brokers and policies are fictional.
with v as (
    insert into desk.vehicles
        (plate, category, make, model, colour, first_registered, mass_kg, list_price_eur, fetched_at)
    values
        ('XV068V', 'Personenauto', 'VOLKSWAGEN', 'GOLF', 'ZWART', '2019-04-19', 1245, 28000, '2026-12-31'),
        ('ZB461X', 'Personenauto', 'VOLKSWAGEN', 'GOLF', 'ZWART', '2019-04-29', 1245, 28000, '2026-12-31'),
        ('GZS95Z', 'Personenauto', 'TOYOTA', 'TOYOTA YARIS', 'ROOD', '2025-01-10', 1225, 33351, '2026-12-31'),
        ('XT722G', 'Personenauto', 'VOLKSWAGEN', 'GOLF', 'BLAUW', '2019-03-29', 1245, 28000, '2026-12-31')
    returning id, plate
)
insert into desk.policies
    (policy_number, holder_name, broker_name, broker_email, starts_on, ends_on, vehicle_id)
select p.policy_number, p.holder_name, p.broker_name, p.broker_email, p.starts_on::date, p.ends_on::date, v.id
from (values
    ('MOT-204817', 'Bakkerij De Vries', 'Van Dijk Assurantiën', 'sanne@vandijk.example', '2024-03-01', '2029-03-01', 'XV068V'),
    ('MOT-318552', 'Jansen Interieurbouw', 'Van Dijk Assurantiën', 'sanne@vandijk.example', '2025-06-01', '2029-06-01', 'ZB461X'),
    ('MOT-402963', 'Studio Meerkerk', 'Haven Verzekeringen', 'joris@haven.example', '2025-02-01', '2029-02-01', 'GZS95Z'),
    ('MOT-117240', 'Fietsenmakerij Bos', 'Haven Verzekeringen', 'joris@haven.example', '2022-01-01', '2026-01-01', 'XT722G')
) as p (policy_number, holder_name, broker_name, broker_email, starts_on, ends_on, plate)
join v using (plate);
