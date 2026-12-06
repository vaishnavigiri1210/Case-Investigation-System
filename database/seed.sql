CREATE TABLE IF NOT EXISTS crime_types (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    crime_category VARCHAR(100) NOT NULL,
    crime_type VARCHAR(150) NOT NULL,
    description TEXT NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY unique_crime_type (crime_category, crime_type)
);


INSERT IGNORE INTO crime_types
(crime_category, crime_type, description)
VALUES

('VIOLENT', 'Murder',
 'Unlawful killing of a person.'),

('VIOLENT', 'Attempt to Murder',
 'Attempt to cause death with the intention or knowledge required by law.'),

('PROPERTY', 'Snatching',
 'Suddenly, quickly or forcibly taking movable property from a person.'),

('PROPERTY', 'Theft',
 'Dishonestly taking movable property without the consent of its owner.'),

('VIOLENT', 'Death by Negligence',
 'Causing death through a negligent or rash act.'),

('PROPERTY', 'Robbery',
 'Theft or extortion involving violence or fear of immediate harm.'),

('PROPERTY', 'Dacoity',
 'Robbery committed or attempted by five or more persons.'),

('PROPERTY', 'Extortion',
 'Intentionally putting a person in fear of injury to obtain property.'),

('VIOLENT', 'Kidnapping',
 'Unlawfully taking or enticing a person away under circumstances covered by law.'),

('VIOLENT', 'Assault',
 'An act or gesture that creates apprehension of criminal force.'),

('VIOLENT', 'Hurt',
 'Causing bodily pain, disease or infirmity to a person.'),

('PROPERTY', 'Cheating',
 'Deceiving a person and dishonestly inducing delivery of property or causing harm.'),

('CYBER', 'Cybercrime',
 'Criminal activity involving computers, digital devices or electronic communication.');
 
 
 
 
 
CREATE TABLE IF NOT EXISTS crime_type_legal_provisions (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    crime_type_id BIGINT UNSIGNED NOT NULL,
    legal_provision_id BIGINT UNSIGNED NOT NULL,

    is_active TINYINT(1) NOT NULL DEFAULT 1,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    UNIQUE KEY unique_crime_provision (
        crime_type_id,
        legal_provision_id
    ),

    CONSTRAINT fk_ctlp_crime_type
        FOREIGN KEY (crime_type_id)
        REFERENCES crime_types(id)
        ON DELETE CASCADE,

    CONSTRAINT fk_ctlp_legal_provision
        FOREIGN KEY (legal_provision_id)
        REFERENCES legal_provisions(id)
        ON DELETE CASCADE
);



INSERT IGNORE INTO crime_type_legal_provisions
(crime_type_id, legal_provision_id)

SELECT
    ct.id,
    lp.id

FROM crime_types ct

JOIN legal_provisions lp
    ON lp.act_id = 1

WHERE
(
    ct.crime_type = 'Murder'
    AND lp.section_number = '103'
)
OR
(
    ct.crime_type = 'Attempt to Murder'
    AND lp.section_number = '109'
)
OR
(
    ct.crime_type = 'Snatching'
    AND lp.section_number = '304'
)
OR
(
    ct.crime_type = 'Theft'
    AND lp.section_number = '303'
)
OR
(
    ct.crime_type = 'Robbery'
    AND lp.section_number = '309'
)
OR
(
    ct.crime_type = 'Dacoity'
    AND lp.section_number = '310'
)
OR
(
    ct.crime_type = 'Extortion'
    AND lp.section_number = '308'
)
OR
(
    ct.crime_type = 'Cheating'
    AND lp.section_number IN ('318', '319')
);



SELECT *
FROM crime_types
ORDER BY crime_category, crime_type;



SELECT
    ct.crime_category,
    ct.crime_type,
    a.short_name,
    lp.section_number,
    lp.section_title

FROM crime_types ct

LEFT JOIN crime_type_legal_provisions ctp
    ON ct.id = ctp.crime_type_id

LEFT JOIN legal_provisions lp
    ON ctp.legal_provision_id = lp.id

LEFT JOIN acts a
    ON lp.act_id = a.id

ORDER BY ct.crime_category, ct.crime_type, lp.section_number;



SELECT
    crime_category,
    COUNT(*) AS total_crime_types
FROM crime_types
GROUP BY crime_category;


SELECT
    id,
    act_id,
    act_name,
    section_number,
    section_title,
    meaning,
    punishment
FROM legal_provisions
WHERE act_id IN (1, 4)
ORDER BY act_id, section_number;











START TRANSACTION;

/* =========================================================
   STEP 1: INSERT MISSING BNS LEGAL PROVISIONS
   Existing provisions will NOT be duplicated.
   BNS Act ID = 1
   ========================================================= */

INSERT INTO legal_provisions
(
    act_id,
    act_name,
    section_number,
    section_title,
    meaning,
    punishment,
    effective_from,
    effective_until,
    is_active
)

SELECT
    1,
    'Bharatiya Nyaya Sanhita, 2023',
    new_lp.section_number,
    new_lp.section_title,
    new_lp.meaning,
    new_lp.punishment,
    '2024-07-01',
    NULL,
    1

FROM
(
    SELECT
        '106' AS section_number,
        'Causing Death by Negligence' AS section_title,
        'Causing the death of a person through a rash or negligent act that does not amount to culpable homicide. Includes specified cases involving negligent driving and failure to report an incident.' AS meaning,
        'Imprisonment up to five years and fine; for a registered medical practitioner performing a medical procedure, imprisonment up to two years and fine. Specified rash and negligent driving cases involving escape without reporting may attract imprisonment up to ten years and fine.' AS punishment

    UNION ALL

    SELECT
        '114',
        'Hurt',
        'A person causes hurt when bodily pain, disease or infirmity is caused to another person.',
        'This section defines hurt and does not independently prescribe a punishment. Punishment is provided under applicable subsequent provisions, including Section 115.'

    UNION ALL

    SELECT
        '115',
        'Voluntarily Causing Hurt',
        'A person voluntarily causes hurt when an act is done with the intention or knowledge that it is likely to cause bodily pain, disease or infirmity, and hurt is actually caused.',
        'Imprisonment up to one year, or fine up to Rs. 10,000, or both, subject to applicable statutory exceptions.'

    UNION ALL

    SELECT
        '130',
        'Assault',
        'An assault occurs when a person makes a gesture or preparation intending or knowing it is likely to cause another person present to apprehend that criminal force is about to be used against them. Mere words alone do not constitute assault.',
        'This section defines assault and does not independently prescribe punishment. Punishment is provided under applicable subsequent provisions, including Section 131.'

    UNION ALL

    SELECT
        '131',
        'Punishment for Assault or Criminal Force Otherwise Than on Grave Provocation',
        'Covers assault or use of criminal force against a person otherwise than on grave and sudden provocation given by that person.',
        'Imprisonment up to three months, or fine up to Rs. 1,000, or both.'

    UNION ALL

    SELECT
        '137',
        'Kidnapping',
        'Kidnapping includes kidnapping from India and kidnapping from lawful guardianship. It covers conveying a person beyond India without legally required consent, or taking or enticing a child or person of unsound mind from lawful guardianship without the guardian’s consent.',
        'Imprisonment up to seven years and fine.'
) AS new_lp

WHERE NOT EXISTS
(
    SELECT 1
    FROM legal_provisions existing_lp
    WHERE existing_lp.act_id = 1
      AND existing_lp.section_number = new_lp.section_number
);


/* =========================================================
   STEP 2: MAP ALL 13 CRIME TYPES TO LEGAL PROVISIONS
   Existing mappings will NOT be duplicated.
   ========================================================= */

INSERT IGNORE INTO crime_type_legal_provisions
(
    crime_type_id,
    legal_provision_id,
    is_active
)

SELECT
    ct.id,
    lp.id,
    1

FROM crime_types ct

JOIN legal_provisions lp

ON

(
    /* MURDER */
    (
        ct.crime_type = 'Murder'
        AND lp.act_id = 1
        AND lp.section_number = '103'
    )

    OR

    /* ATTEMPT TO MURDER */
    (
        ct.crime_type = 'Attempt to Murder'
        AND lp.act_id = 1
        AND lp.section_number = '109'
    )

    OR

    /* SNATCHING */
    (
        ct.crime_type = 'Snatching'
        AND lp.act_id = 1
        AND lp.section_number = '304'
    )

    OR

    /* THEFT */
    (
        ct.crime_type = 'Theft'
        AND lp.act_id = 1
        AND lp.section_number = '303'
    )

    OR

    /* DEATH BY NEGLIGENCE */
    (
        ct.crime_type = 'Death by Negligence'
        AND lp.act_id = 1
        AND lp.section_number = '106'
    )

    OR

    /* ROBBERY */
    (
        ct.crime_type = 'Robbery'
        AND lp.act_id = 1
        AND lp.section_number = '309'
    )

    OR

    /* DACOITY */
    (
        ct.crime_type = 'Dacoity'
        AND lp.act_id = 1
        AND lp.section_number = '310'
    )

    OR

    /* EXTORTION */
    (
        ct.crime_type = 'Extortion'
        AND lp.act_id = 1
        AND lp.section_number = '308'
    )

    OR

    /* KIDNAPPING */
    (
        ct.crime_type = 'Kidnapping'
        AND lp.act_id = 1
        AND lp.section_number = '137'
    )

    OR

    /* ASSAULT */
    (
        ct.crime_type = 'Assault'
        AND lp.act_id = 1
        AND lp.section_number IN ('130', '131')
    )

    OR

    /* HURT */
    (
        ct.crime_type = 'Hurt'
        AND lp.act_id = 1
        AND lp.section_number IN ('114', '115')
    )

    OR

    /* CHEATING */
    (
        ct.crime_type = 'Cheating'
        AND lp.act_id = 1
        AND lp.section_number IN ('318', '319')
    )

    OR

    /* CYBERCRIME - INFORMATION TECHNOLOGY ACT */
    (
        ct.crime_type = 'Cybercrime'
        AND lp.act_id = 4
        AND lp.section_number IN ('66', '66C', '66D', '66E', '67')
    )
);

COMMIT;


/* =========================================================
   STEP 3: FINAL CRIME TYPE AND LEGAL PROVISION REPORT
   ========================================================= */

SELECT
    ct.id AS crime_type_id,
    ct.crime_category,
    ct.crime_type,

    a.short_name AS act_short_name,

    lp.section_number,
    lp.section_title,
    lp.meaning,
    lp.punishment

FROM crime_types ct

LEFT JOIN crime_type_legal_provisions ctp
    ON ct.id = ctp.crime_type_id
    AND ctp.is_active = 1

LEFT JOIN legal_provisions lp
    ON ctp.legal_provision_id = lp.id
    AND lp.is_active = 1

LEFT JOIN acts a
    ON lp.act_id = a.id

ORDER BY
    ct.crime_category,
    ct.crime_type,
    a.short_name,
    lp.section_number;

SELECT
    ct.crime_category,
    ct.crime_type,
    COUNT(DISTINCT ctp.legal_provision_id) AS total_mapped_sections
FROM crime_types ct
LEFT JOIN crime_type_legal_provisions ctp
    ON ct.id = ctp.crime_type_id
    AND ctp.is_active = 1
GROUP BY ct.id, ct.crime_category, ct.crime_type
ORDER BY ct.crime_category, ct.crime_type;






















START TRANSACTION;

/* =========================================================
   1. ADD MISSING ACT
   Prevention of Damage to Public Property Act, 1984
   ========================================================= */

INSERT INTO acts
(
    act_name,
    short_name,
    act_year,
    jurisdiction,
    crime_category,
    description,
    is_active
)
SELECT
    'Prevention of Damage to Public Property Act, 1984',
    'PDPPA',
    1984,
    'CENTRAL',
    'Public Order',
    'An Act providing for prevention of damage to public property and related matters.',
    1
WHERE NOT EXISTS
(
    SELECT 1
    FROM acts
    WHERE short_name = 'PDPPA'
       OR act_name = 'Prevention of Damage to Public Property Act, 1984'
);


/* =========================================================
   2. ADD MISSING BNS DOCUMENT-RELATED PROVISIONS
   Existing BNS Act ID = 1
   ========================================================= */

INSERT INTO legal_provisions (
    act_id,
    act_name,
    section_number,
    section_title,
    meaning,
    punishment,
    effective_from,
    effective_until,
    is_active
)
SELECT
    1,
    'Bharatiya Nyaya Sanhita, 2023',
    s.section_number,
    s.section_title,
    s.meaning,
    s.punishment,
    '2024-07-01',
    NULL,
    1
FROM (
    SELECT
        '335' AS section_number,
        'Making a False Document' AS section_title,
        'Covers dishonestly or fraudulently making, signing, sealing, executing or materially altering a document or electronic record without lawful authority, or causing another person to execute or alter it through deception or incapacity.' AS meaning,
        'This is a definitional provision. It does not independently prescribe punishment. Applicable punishment is provided under provisions such as Sections 336 to 344.' AS punishment

    UNION ALL SELECT
        '336',
        'Forgery',
        'Covers making a false document or electronic record with intent to cause damage or injury, support a claim or title, induce delivery of property, create a contract or commit fraud.',
        'General forgery: imprisonment up to two years, or fine, or both. Forgery intended for cheating: imprisonment up to seven years and fine. Forgery intended to harm reputation: imprisonment up to three years and fine.'

    UNION ALL SELECT
        '337',
        'Forgery of Record of Court or Public Register',
        'Covers forgery of court records, government identity documents including voter ID and Aadhaar, birth or marriage registers, official certificates and specified documents made by public servants.',
        'Imprisonment up to seven years and fine.'

    UNION ALL SELECT
        '338',
        'Forgery of Valuable Security, Will, etc.',
        'Covers forgery of valuable securities, wills, adoption authorities, documents authorising transfer or receipt of valuable securities, and specified receipts or acknowledgements of money or property.',
        'Imprisonment for life, or imprisonment up to ten years, and fine.'

    UNION ALL SELECT
        '339',
        'Possession of Forged Document Described in Section 337 or 338',
        'Covers knowingly possessing forged documents or electronic records described in Sections 337 or 338 with the intention of fraudulently or dishonestly using them as genuine.',
        'For documents under Section 337: imprisonment up to seven years and fine. For documents under Section 338: imprisonment for life, or imprisonment up to seven years, and fine.'

    UNION ALL SELECT
        '340',
        'Forged Document or Electronic Record and Using It as Genuine',
        'Defines a document or electronic record made wholly or partly by forgery as a forged document or electronic record. Covers fraudulently or dishonestly using such a document as genuine while knowing or having reason to believe it is forged.',
        'Punished in the same manner as if the person had forged the document or electronic record.'

    UNION ALL SELECT
        '341',
        'Making or Possessing Counterfeit Seal with Intent to Commit Forgery',
        'Covers making, counterfeiting or possessing counterfeit seals, plates or instruments intended to facilitate forgery of valuable securities or other documents covered by the section.',
        'For forgery connected with Section 338: imprisonment for life or up to seven years and fine. For other specified forgery: imprisonment up to seven years and fine. Mere knowing possession of a counterfeit instrument: imprisonment up to three years and fine.'

    UNION ALL SELECT
        '342',
        'Counterfeiting Device or Mark Used for Authenticating Documents',
        'Covers counterfeiting authentication devices or marks on materials used for valuable securities and other specified documents, and possessing such counterfeit-marked material with the required intent.',
        'For documents described in Section 338: imprisonment for life or up to seven years and fine. For other specified documents: imprisonment up to seven years and fine.'

    UNION ALL SELECT
        '343',
        'Fraudulent Cancellation or Destruction of Will or Valuable Security',
        'Covers fraudulently or dishonestly cancelling, destroying, defacing or concealing a will, authority to adopt or valuable security with intent to cause damage or injury.',
        'Imprisonment for life, or imprisonment up to seven years, and fine.'

    UNION ALL SELECT
        '344',
        'Falsification of Accounts',
        'Covers wilful destruction, alteration, mutilation or falsification of books, electronic records, papers, writings, valuable securities or accounts by an employee or person acting in such capacity with intent to defraud.',
        'Imprisonment up to seven years, or fine, or both.'
) AS s
WHERE NOT EXISTS (
    SELECT 1
    FROM legal_provisions existing
    WHERE existing.act_id = 1
      AND existing.section_number = s.section_number
);


/* =========================================================
   3. ADD PUBLIC PROPERTY ACT LEGAL PROVISIONS
   Dynamically obtains the new Act ID using PDPPA.
   ========================================================= */

INSERT INTO legal_provisions (
    act_id,
    act_name,
    section_number,
    section_title,
    meaning,
    punishment,
    effective_from,
    effective_until,
    is_active
)
SELECT
    a.id,
    a.act_name,
    s.section_number,
    s.section_title,
    s.meaning,
    s.punishment,
    '1984-01-28',
    NULL,
    1
FROM acts a
JOIN (
    SELECT
        '3' AS section_number,
        'Mischief Causing Damage to Public Property' AS section_title,
        'Covers committing mischief by damaging public property owned by or controlled by the Central Government, State Government, local authority or other specified public institutions. Includes specified essential infrastructure and public transportation property.' AS meaning,
        'General public property: imprisonment up to five years and fine. Specified infrastructure and public transportation property: rigorous imprisonment from six months to five years and fine, subject to the statutory proviso.' AS punishment

    UNION ALL SELECT
        '4',
        'Mischief Causing Damage to Public Property by Fire or Explosive Substance',
        'Covers causing damage to public property through fire or explosive substances in circumstances covered by Section 3.',
        'Rigorous imprisonment from one year to ten years and fine. The statutory proviso permits a lesser sentence for special reasons recorded by the court.'
) AS s
WHERE a.short_name = 'PDPPA'
AND NOT EXISTS (
    SELECT 1
    FROM legal_provisions existing
    WHERE existing.act_id = a.id
      AND existing.section_number = s.section_number
);




/* =========================================================
   4. COMMIT ALL INSERTIONS
   ========================================================= */

COMMIT;


/* =========================================================
   5. FINAL INSERTION REPORT
   ========================================================= */

SELECT
    a.id AS act_id,
    a.short_name,
    a.act_name,
    COUNT(lp.id) AS total_legal_provisions

FROM acts a

LEFT JOIN legal_provisions lp
    ON a.id = lp.act_id

WHERE a.short_name IN ('BNS', 'PDPPA')

GROUP BY
    a.id,
    a.short_name,
    a.act_name

ORDER BY a.id;


/* SHOW NEW DOCUMENT-RELATED BNS PROVISIONS */

SELECT
    act_name,
    section_number,
    section_title,
    meaning,
    punishment

FROM legal_provisions

WHERE act_id = 1
AND section_number IN
(
    '335','336','337','338','339',
    '340','341','342','343','344'
)

ORDER BY CAST(section_number AS UNSIGNED);


/* SHOW NEW PUBLIC PROPERTY ACT PROVISIONS */

SELECT
    a.act_name,
    lp.section_number,
    lp.section_title,
    lp.meaning,
    lp.punishment

FROM legal_provisions lp

JOIN acts a ON a.id = lp.act_id

WHERE a.short_name = 'PDPPA'

ORDER BY lp.section_number;



SELECT
    crime_category,
    COUNT(*) AS total_acts
FROM acts
GROUP BY crime_category
ORDER BY total_acts DESC;

SELECT
    id,
    act_name,
    short_name,
    act_year,
    jurisdiction,
    crime_category
FROM acts
ORDER BY crime_category, act_name;

SELECT
    crime_category,
    COUNT(*) AS current_count,
    GREATEST(0, 5 - COUNT(*)) AS required_new_acts
FROM acts
GROUP BY crime_category
ORDER BY crime_category;


CREATE TABLE IF NOT EXISTS act_category_mapping (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    act_id BIGINT UNSIGNED NOT NULL,
    crime_category VARCHAR(100) NOT NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    UNIQUE KEY unique_act_category (act_id, crime_category),

    CONSTRAINT fk_act_category
        FOREIGN KEY (act_id)
        REFERENCES acts(id)
        ON DELETE CASCADE
);



INSERT IGNORE INTO act_category_mapping (
    act_id,
    crime_category
)
SELECT
    id,
    crime_category
FROM acts;


SELECT
    crime_category,
    COUNT(DISTINCT act_id) AS total_acts,
    GREATEST(0, 5 - COUNT(DISTINCT act_id)) AS remaining
FROM act_category_mapping
WHERE is_active = 1
GROUP BY crime_category
ORDER BY crime_category;






















































































INSERT INTO acts (
    act_name,
    short_name,
    act_year,
    jurisdiction,
    crime_category,
    description,
    is_active
)
SELECT
    s.act_name,
    s.short_name,
    s.act_year,
    s.jurisdiction,
    s.crime_category,
    s.description,
    1
FROM (
    SELECT
        'Prevention of Blackmarketing and Maintenance of Supplies of Essential Commodities Act, 1980' AS act_name,
        'PBMMSEC' AS short_name,
        1980 AS act_year,
        'CENTRAL' AS jurisdiction,
        'Black Marketing' AS crime_category,
        'Prevents black marketing and protects the supply of essential commodities.' AS description

    UNION ALL SELECT
        'Commissions for Protection of Child Rights Act, 2005',
        'CPCRA', 2005, 'CENTRAL', 'Child Protection',
        'Establishes commissions for protection of child rights.'

    UNION ALL SELECT
        'Child and Adolescent Labour (Prohibition and Regulation) Act, 1986',
        'CALPRA', 1986, 'CENTRAL', 'Child Protection',
        'Prohibits and regulates employment of children and adolescents.'

    UNION ALL SELECT
        'Infant Milk Substitutes, Feeding Bottles and Infant Foods (Regulation of Production, Supply and Distribution) Act, 1992',
        'IMSFBA', 1992, 'CENTRAL', 'Child Protection',
        'Regulates production, supply and distribution of infant milk substitutes and feeding products.'

    UNION ALL SELECT
        'Orphanages and Other Charitable Homes (Supervision and Control) Act, 1960',
        'OOCHSCA', 1960, 'CENTRAL', 'Child Protection',
        'Provides supervision and control of orphanages and specified charitable homes.'

    UNION ALL SELECT
        'Sexual Harassment of Women at Workplace (Prevention, Prohibition and Redressal) Act, 2013',
        'SHWWPPR', 2013, 'CENTRAL', 'Women Protection',
        'Provides protection against sexual harassment of women at workplaces.'

    UNION ALL SELECT
        'National Commission for Women Act, 1990',
        'NCWA', 1990, 'CENTRAL', 'Women Protection',
        'Establishes the National Commission for Women.'

    UNION ALL SELECT
        'Commission of Sati (Prevention) Act, 1987',
        'CSPA', 1987, 'CENTRAL', 'Women Protection',
        'Provides for prevention of sati and its glorification.'

    UNION ALL SELECT
        'Maternity Benefit Act, 1961',
        'MBA', 1961, 'CENTRAL', 'Women Protection',
        'Regulates maternity benefits and employment protections for women.'

    UNION ALL SELECT
        'Medical Termination of Pregnancy Act, 1971',
        'MTPA', 1971, 'CENTRAL', 'Women Protection',
        'Regulates termination of pregnancy under specified legal conditions.'

    UNION ALL SELECT
        'Legal Metrology Act, 2009',
        'LMA', 2009, 'CENTRAL', 'Consumer Offences',
        'Regulates weights, measures and trade in goods sold by weight, measure or number.'

    UNION ALL SELECT
        'Bureau of Indian Standards Act, 2016',
        'BIS ACT', 2016, 'CENTRAL', 'Consumer Offences',
        'Provides for standardisation, certification and quality assurance of goods.'

    UNION ALL SELECT
        'National Food Security Act, 2013',
        'NFSA', 2013, 'CENTRAL', 'Consumer Offences',
        'Provides for food and nutritional security and related consumer entitlements.'

    UNION ALL SELECT
        'Warehousing (Development and Regulation) Act, 2007',
        'WDRA', 2007, 'CENTRAL', 'Financial Fraud',
        'Regulates warehouses and negotiable warehouse receipts.'

    UNION ALL SELECT
        'Chit Funds Act, 1982',
        'CHIT FUNDS', 1982, 'CENTRAL', 'Financial Fraud',
        'Regulates chit fund transactions and protects subscribers.'

    UNION ALL SELECT
        'Payment and Settlement Systems Act, 2007',
        'PSS ACT', 2007, 'CENTRAL', 'Financial Fraud',
        'Regulates payment systems in India.'

    UNION ALL SELECT
        'Depositories Act, 1996',
        'DEPOSITORIES ACT', 1996, 'CENTRAL', 'Securities Fraud',
        'Provides the legal framework for depositories and securities held in electronic form.'

    UNION ALL SELECT
        'Securities Contracts (Regulation) Act, 1956',
        'SCRA', 1956, 'CENTRAL', 'Securities Fraud',
        'Regulates securities contracts and stock exchanges.'
) AS s
WHERE NOT EXISTS (
    SELECT 1
    FROM acts a
    WHERE a.act_name = s.act_name
       OR a.short_name = s.short_name
);


SELECT crime_category, COUNT(*) AS total_acts
FROM acts
GROUP BY crime_category
ORDER BY crime_category;







INSERT INTO acts
(
    act_name,
    short_name,
    act_year,
    jurisdiction,
    crime_category,
    description,
    is_active,
    created_at,
    updated_at
)

SELECT
    s.act_name,
    s.short_name,
    s.act_year,
    s.jurisdiction,
    s.crime_category,
    s.description,
    1,
    NOW(),
    NOW()
FROM
(
    SELECT
    'Protection of Civil Rights Act, 1955' AS act_name,
    'PCR ACT' AS short_name,
    1955 AS act_year,
    'CENTRAL' AS jurisdiction,
    'Atrocities' AS crime_category,
    'Provides legal measures against the practice of untouchability and related offences.' AS description

    UNION ALL SELECT
    'Maharashtra Prevention of Dangerous Activities Act, 1981',
    'MPDA',
    1981,
    'MAHARASHTRA',
    'Black Marketing',
    'Provides preventive detention measures for activities including black marketing of essential commodities.'

    UNION ALL SELECT
    'Competition Act, 2002',
    'COMPETITION ACT',
    2002,
    'CENTRAL',
    'Corporate Fraud',
    'Regulates anti-competitive practices, abuse of dominant position and combinations.'

    UNION ALL SELECT
    'Insolvency and Bankruptcy Code, 2016',
    'IBC',
    2016,
    'CENTRAL',
    'Corporate Fraud',
    'Provides a legal framework for insolvency resolution and bankruptcy of companies and individuals.'

    UNION ALL SELECT
    'Limited Liability Partnership Act, 2008',
    'LLP ACT',
    2008,
    'CENTRAL',
    'Corporate Fraud',
    'Regulates limited liability partnerships and their legal obligations.'

    UNION ALL SELECT
    'Indian Contract Act, 1872',
    'CONTRACT ACT',
    1872,
    'CENTRAL',
    'Corporate Fraud',
    'Provides the legal framework governing contracts, misrepresentation and contractual obligations.'

    UNION ALL SELECT
    'Geographical Indications of Goods (Registration and Protection) Act, 1999',
    'GI ACT',
    1999,
    'CENTRAL',
    'Counterfeiting',
    'Protects geographical indications against unauthorised use and misrepresentation.'

    UNION ALL SELECT
    'Designs Act, 2000',
    'DESIGNS ACT',
    2000,
    'CENTRAL',
    'Counterfeiting',
    'Provides protection for registered industrial designs against unauthorised imitation.'

    UNION ALL SELECT
    'Patents Act, 1970',
    'PATENTS ACT',
    1970,
    'CENTRAL',
    'Counterfeiting',
    'Provides legal protection for patents and addresses infringement of patent rights.'

    UNION ALL SELECT
    'Digital Personal Data Protection Act, 2023',
    'DPDP ACT',
    2023,
    'CENTRAL',
    'Cybercrime',
    'Regulates processing of digital personal data and obligations relating to data protection.'

    UNION ALL SELECT
    'Aadhaar (Targeted Delivery of Financial and Other Subsidies, Benefits and Services) Act, 2016',
    'AADHAAR ACT',
    2016,
    'CENTRAL',
    'Cybercrime',
    'Regulates Aadhaar identification and related offences involving identity information.'

    UNION ALL SELECT
    'Indian Telegraph Act, 1885',
    'TELEGRAPH ACT',
    1885,
    'CENTRAL',
    'Cybercrime',
    'Regulates telegraph and communication infrastructure and related unlawful activities.'

    UNION ALL SELECT
    'Banning of Unregulated Deposit Schemes Act, 2019',
    'BUDS ACT',
    2019,
    'CENTRAL',
    'Deposit Fraud',
    'Prohibits unregulated deposit schemes and provides measures against fraudulent deposit collection.'

    UNION ALL SELECT
    'Reserve Bank of India Act, 1934',
    'RBI ACT',
    1934,
    'CENTRAL',
    'Deposit Fraud',
    'Provides the statutory framework for the Reserve Bank of India and specified financial regulation.'

    UNION ALL SELECT
    'Hindu Marriage Act, 1955',
    'HINDU MARRIAGE ACT',
    1955,
    'CENTRAL',
    'Domestic Violence',
    'Regulates marriage and matrimonial rights and remedies under Hindu personal law.'

    UNION ALL SELECT
    'Special Marriage Act, 1954',
    'SPECIAL MARRIAGE ACT',
    1954,
    'CENTRAL',
    'Domestic Violence',
    'Provides a civil framework for marriage and related matrimonial remedies.'

    UNION ALL SELECT
    'Family Courts Act, 1984',
    'FAMILY COURTS ACT',
    1984,
    'CENTRAL',
    'Domestic Violence',
    'Provides for establishment of family courts to deal with family and matrimonial disputes.'

    UNION ALL SELECT
    'Drugs and Magic Remedies (Objectionable Advertisements) Act, 1954',
    'DMR ACT',
    1954,
    'CENTRAL',
    'Drug Regulation',
    'Controls objectionable advertisements relating to drugs and alleged magical remedies.'

    UNION ALL SELECT
    'Pharmacy Act, 1948',
    'PHARMACY ACT',
    1948,
    'CENTRAL',
    'Drug Regulation',
    'Regulates the pharmacy profession and qualifications for pharmacy practice.'

    UNION ALL SELECT
    'Prevention of Illicit Traffic in Narcotic Drugs and Psychotropic Substances Act, 1988',
    'PITNDPS ACT',
    1988,
    'CENTRAL',
    'Drug Offences',
    'Provides preventive measures against illicit traffic in narcotic drugs and psychotropic substances.'

    UNION ALL SELECT
    'Representation of the People Act, 1950',
    'RPA 1950',
    1950,
    'CENTRAL',
    'Election Offences',
    'Regulates allocation of seats and preparation of electoral rolls.'

    UNION ALL SELECT
    'Delimitation Act, 2002',
    'DELIMITATION ACT',
    2002,
    'CENTRAL',
    'Election Offences',
    'Provides for delimitation of constituencies and related electoral boundaries.'

    UNION ALL SELECT
    'Presidential and Vice-Presidential Elections Act, 1952',
    'PVP ELECTIONS ACT',
    1952,
    'CENTRAL',
    'Election Offences',
    'Regulates the conduct of elections to the offices of President and Vice-President.'

    UNION ALL SELECT
    'Water (Prevention and Control of Pollution) Act, 1974',
    'WATER ACT',
    1974,
    'CENTRAL',
    'Environmental Offences',
    'Provides for prevention and control of water pollution.'

    UNION ALL SELECT
    'Air (Prevention and Control of Pollution) Act, 1981',
    'AIR ACT',
    1981,
    'CENTRAL',
    'Environmental Offences',
    'Provides for prevention, control and abatement of air pollution.'

    UNION ALL SELECT
    'Biological Diversity Act, 2002',
    'BIOLOGICAL DIVERSITY ACT',
    2002,
    'CENTRAL',
    'Environmental Offences',
    'Regulates conservation of biological diversity and sustainable use of biological resources.'

    UNION ALL SELECT
    'National Green Tribunal Act, 2010',
    'NGT ACT',
    2010,
    'CENTRAL',
    'Environmental Offences',
    'Establishes the National Green Tribunal for effective disposal of environmental cases.'

    UNION ALL SELECT
    'Bankers Books Evidence Act, 1891',
    'BANKERS BOOKS ACT',
    1891,
    'CENTRAL',
    'Evidence',
    'Provides rules relating to admissibility of entries in bankers books as evidence.'

    UNION ALL SELECT
    'Petroleum Act, 1934',
    'PETROLEUM ACT',
    1934,
    'CENTRAL',
    'Explosives',
    'Regulates import, transport, storage, production and possession of petroleum.'

    UNION ALL SELECT
    'Atomic Energy Act, 1962',
    'ATOMIC ENERGY ACT',
    1962,
    'CENTRAL',
    'Explosive Offences',
    'Regulates development and use of atomic energy and related hazardous materials.'

    UNION ALL SELECT
    'Inflammable Substances Act, 1952',
    'INFLAMMABLE SUBSTANCES ACT',
    1952,
    'CENTRAL',
    'Explosives',
    'Regulates specified inflammable substances and related activities.'

    UNION ALL SELECT
    'Agricultural Produce (Grading and Marking) Act, 1937',
    'AGMARK ACT',
    1937,
    'CENTRAL',
    'Food Safety',
    'Provides for grading and marking standards for agricultural produce.'

    UNION ALL SELECT
    'Citizenship Act, 1955',
    'CITIZENSHIP ACT',
    1955,
    'CENTRAL',
    'Foreigners Registration',
    'Regulates acquisition and determination of Indian citizenship.'

    UNION ALL SELECT
    'Passport (Entry into India) Act, 1920',
    'PASSPORT ENTRY ACT',
    1920,
    'CENTRAL',
    'Immigration Offences',
    'Regulates entry into India through passport and related travel documentation requirements.'

    

    UNION ALL SELECT
    'Forest (Conservation) Act, 1980',
    'FOREST CONSERVATION ACT',
    1980,
    'CENTRAL',
    'Forest Offences',
    'Regulates diversion of forest land for non-forest purposes.'

    UNION ALL SELECT
    'Scheduled Tribes and Other Traditional Forest Dwellers (Recognition of Forest Rights) Act, 2006',
    'FOREST RIGHTS ACT',
    2006,
    'CENTRAL',
    'Forest Offences',
    'Recognises and provides a framework for forest rights of eligible forest-dwelling communities.'

    UNION ALL SELECT
    'Lotteries (Regulation) Act, 1998',
    'LOTTERIES ACT',
    1998,
    'CENTRAL',
    'Gambling',
    'Regulates lotteries and prohibits specified unauthorised lottery activities.'

    UNION ALL SELECT
    'Public Gambling Act, 1867',
    'PUBLIC GAMBLING ACT',
    1867,
    'CENTRAL',
    'Gambling',
    'Provides legal provisions relating to public gambling and common gaming houses.'

    UNION ALL SELECT
    'Probation of Offenders Act, 1958',
    'PROBATION ACT',
    1958,
    'CENTRAL',
    'General Criminal Offences',
    'Provides for release of certain offenders on probation or after admonition.'

    UNION ALL SELECT
    'Criminal Law Amendment Act, 1908',
    'CRIMINAL LAW AMENDMENT ACT',
    1908,
    'CENTRAL',
    'General Criminal Offences',
    'Provides legal provisions relating to unlawful associations and specified criminal activities.'

    UNION ALL SELECT
    'Bonded Labour System (Abolition) Act, 1976',
    'BONDED LABOUR ACT',
    1976,
    'CENTRAL',
    'Human Trafficking',
    'Abolishes bonded labour and prohibits systems involving bonded labour.'

    UNION ALL SELECT
    'Emigration Act, 1983',
    'EMIGRATION ACT 2',
    1983,
    'CENTRAL',
    'Human Trafficking',
    'Regulates overseas recruitment and emigration processes relevant to trafficking investigations.'

    UNION ALL SELECT
    'Foreign Exchange Management Act, 1999',
    'FEMA',
    1999,
    'CENTRAL',
    'Money Laundering',
    'Regulates foreign exchange transactions and related compliance requirements.'

    UNION ALL SELECT
    'Black Money (Undisclosed Foreign Income and Assets) and Imposition of Tax Act, 2015',
    'BLACK MONEY ACT',
    2015,
    'CENTRAL',
    'Money Laundering',
    'Provides measures relating to undisclosed foreign income and assets.'

    UNION ALL SELECT
    'Fugitive Economic Offenders Act, 2018',
    'FEO ACT',
    2018,
    'CENTRAL',
    'Money Laundering',
    'Provides measures for confiscation of properties of fugitive economic offenders.'

    UNION ALL SELECT
    'National Investigation Agency Act, 2008',
    'NIA ACT',
    2008,
    'CENTRAL',
    'National Security',
    'Establishes the National Investigation Agency to investigate specified offences.'

    UNION ALL SELECT
    'National Security Act, 1980',
    'NSA',
    1980,
    'CENTRAL',
    'National Security',
    'Provides for preventive detention in specified circumstances affecting national security and public order.'

    UNION ALL SELECT
    'Conservation of Foreign Exchange and Prevention of Smuggling Activities Act, 1974',
    'COFEPOSA',
    1974,
    'CENTRAL',
    'Smuggling',
    'Provides for preventive detention to address foreign exchange violations and smuggling activities.'

    UNION ALL SELECT
    'Foreign Trade (Development and Regulation) Act, 1992',
    'FTDR ACT',
    1992,
    'CENTRAL',
    'Smuggling',
    'Regulates foreign trade and import-export activities.'

    UNION ALL SELECT
    'Public Records Act, 1993',
    'PUBLIC RECORDS ACT',
    1993,
    'CENTRAL',
    'Official Secrets',
    'Regulates management, preservation and handling of public records.'

    UNION ALL SELECT
    'Registration Act, 1908',
    'REGISTRATION ACT',
    1908,
    'CENTRAL',
    'Property Fraud',
    'Regulates registration of documents relating to immovable property and other specified instruments.'

    UNION ALL SELECT
    'Transfer of Property Act, 1882',
    'TRANSFER PROPERTY ACT',
    1882,
    'CENTRAL',
    'Property Fraud',
    'Regulates transfer of property and related legal interests.'

    UNION ALL SELECT
    'Real Estate (Regulation and Development) Act, 2016',
    'RERA',
    2016,
    'CENTRAL',
    'Property Fraud',
    'Regulates the real estate sector and protects buyers against specified unfair practices.'

    UNION ALL SELECT
    'Railway Property (Unlawful Possession) Act, 1966',
    'RPUP ACT',
    1966,
    'CENTRAL',
    'Railway Offences',
    'Provides for prevention of unlawful possession of railway property.'

    UNION ALL SELECT
    'Metro Railways (Operation and Maintenance) Act, 2002',
    'METRO RAILWAYS ACT',
    2002,
    'CENTRAL',
    'Railway Offences',
    'Regulates operation and maintenance of metro railway systems.'

    UNION ALL SELECT
    'Carriage by Road Act, 2007',
    'CARRIAGE BY ROAD ACT',
    2007,
    'CENTRAL',
    'Traffic Offences',
    'Regulates common carriers and carriage of goods by road.'

    UNION ALL SELECT
    'National Highways Act, 1956',
    'NATIONAL HIGHWAYS ACT',
    1956,
    'CENTRAL',
    'Traffic Offences',
    'Provides for declaration, development and maintenance of national highways.'

    UNION ALL SELECT
    'Transplantation of Human Organs and Tissues Act, 1994',
    'THOTA',
    1994,
    'CENTRAL',
    'Medical Offences',
    'Regulates removal, storage and transplantation of human organs and tissues.'

    UNION ALL SELECT
    'Clinical Establishments (Registration and Regulation) Act, 2010',
    'CLINICAL ESTABLISHMENTS ACT',
    2010,
    'CENTRAL',
    'Medical Offences',
    'Provides for registration and regulation of clinical establishments.'

    UNION ALL SELECT
    'National Medical Commission Act, 2019',
    'NMC ACT',
    2019,
    'CENTRAL',
    'Medical Offences',
    'Regulates medical education and the medical profession through the National Medical Commission.'

    UNION ALL SELECT
    'Mental Healthcare Act, 2017',
    'MENTAL HEALTHCARE ACT',
    2017,
    'CENTRAL',
    'Medical Offences',
    'Provides for mental healthcare services and protection of rights of persons with mental illness.'

    UNION ALL SELECT
    'Mines and Minerals (Development and Regulation) Act, 1957',
    'MMDR ACT',
    1957,
    'CENTRAL',
    'Wildlife Crime',
    'Regulates mining activities and development of minerals, including environmental compliance.'

    UNION ALL SELECT
    'Public Liability Insurance Act, 1991',
    'PUBLIC LIABILITY ACT',
    1991,
    'CENTRAL',
    'Environmental Offences',
    'Provides immediate relief to persons affected by accidents involving hazardous substances.'


) AS s

WHERE NOT EXISTS
(
    SELECT 1
    FROM acts a
    WHERE a.act_name = s.act_name
       OR a.short_name = s.short_name
);


SELECT
    crime_category,
    COUNT(*) AS total_acts
FROM acts





GROUP BY crime_category
ORDER BY crime_category;






INSERT INTO legal_provisions
(
    act_id,
    act_name,
    section_number,
    section_title,
    meaning,
    punishment,
    effective_from,
    is_active,
    created_at,
    updated_at
)
SELECT
    a.id,
    s.act_name,
    s.section_number,
    s.section_title,
    s.meaning,
    s.punishment,
    s.effective_from,
    1,
    NOW(),
    NOW()
FROM
(
    SELECT
    'Bharatiya Nyaya Sanhita, 2023' AS act_name,
    '103' AS section_number,
    'Punishment for murder' AS section_title,
    'Deals with punishment for committing murder.' AS meaning,
    'Death or imprisonment for life and fine.' AS punishment,
    '2024-07-01' AS effective_from

    UNION ALL SELECT
    'Bharatiya Nyaya Sanhita, 2023',
    '106',
    'Causing death by negligence',
    'Deals with causing death through rash or negligent acts not amounting to culpable homicide.',
    'May extend to 5 years imprisonment and fine; specific provisions apply to registered medical practitioners and negligent driving.',
    '2024-07-01'

    UNION ALL SELECT
    'Bharatiya Nyaya Sanhita, 2023',
    '109',
    'Attempt to murder',
    'Deals with acts committed with intention or knowledge that would constitute murder if death occurred.',
    'May extend to 10 years imprisonment and fine; if hurt is caused, imprisonment for life or the prescribed punishment.',
    '2024-07-01'

    UNION ALL SELECT
    'Bharatiya Nyaya Sanhita, 2023',
    '303',
    'Theft',
    'Deals with dishonestly taking movable property out of another person’s possession without consent.',
    'Generally may extend to 3 years imprisonment, fine or both; enhanced provisions apply to repeat offences.',
    '2024-07-01'

    UNION ALL SELECT
    'Bharatiya Nyaya Sanhita, 2023',
    '304',
    'Snatching',
    'Deals with suddenly, quickly or forcibly taking movable property from a person or their possession.',
    'May extend to 3 years imprisonment and fine.',
    '2024-07-01'

    UNION ALL SELECT
    'Bharatiya Nyaya Sanhita, 2023',
    '308',
    'Extortion',
    'Deals with intentionally putting a person in fear of injury to dishonestly obtain property or valuable security.',
    'Punishment varies according to the subsection and circumstances of extortion.',
    '2024-07-01'

    UNION ALL SELECT
    'Bharatiya Nyaya Sanhita, 2023',
    '309',
    'Robbery',
    'Deals with theft or extortion involving violence, attempted violence or fear of instant harm.',
    'Generally may extend to 10 years rigorous imprisonment and fine; aggravated circumstances attract enhanced punishment.',
    '2024-07-01'

    UNION ALL SELECT
    'Bharatiya Nyaya Sanhita, 2023',
    '310',
    'Dacoity',
    'Deals with robbery committed or attempted by five or more persons acting conjointly.',
    'Imprisonment for life or rigorous imprisonment up to 10 years and fine.',
    '2024-07-01'

    UNION ALL SELECT
    'Bharatiya Nyaya Sanhita, 2023',
    '137',
    'Kidnapping',
    'Deals with kidnapping from India or from lawful guardianship.',
    'May extend to 7 years imprisonment and fine.',
    '2024-07-01'

    UNION ALL SELECT
    'Bharatiya Nyaya Sanhita, 2023',
    '130',
    'Assault',
    'Defines assault involving gestures or preparations causing a person to apprehend use of criminal force.',
    'Punishment is provided under the applicable provisions, including section 131.',
    '2024-07-01'

    UNION ALL SELECT
    'Bharatiya Nyaya Sanhita, 2023',
    '131',
    'Punishment for assault or criminal force otherwise than on grave provocation',
    'Deals with punishment for assault or criminal force where grave provocation does not apply.',
    'May extend to 3 months imprisonment or fine up to Rs. 1,000 or both.',
    '2024-07-01'

    UNION ALL SELECT
    'Bharatiya Nyaya Sanhita, 2023',
    '114',
    'Hurt',
    'Defines hurt as causing bodily pain, disease or infirmity to a person.',
    'Punishment is provided under the applicable hurt provisions, including section 115.',
    '2024-07-01'

    UNION ALL SELECT
    'Bharatiya Nyaya Sanhita, 2023',
    '115',
    'Voluntarily causing hurt',
    'Deals with intentionally causing bodily pain, disease or infirmity to another person.',
    'May extend to 1 year imprisonment or fine up to Rs. 10,000 or both.',
    '2024-07-01'

    UNION ALL SELECT
    'Bharatiya Nyaya Sanhita, 2023',
    '318',
    'Cheating',
    'Deals with deception that fraudulently or dishonestly induces a person to deliver property or act or omit to act.',
    'Punishment varies by subsection; aggravated forms may extend to 7 years imprisonment and fine.',
    '2024-07-01'

    UNION ALL SELECT
    'Bharatiya Nyaya Sanhita, 2023',
    '319',
    'Cheating by personation',
    'Deals with cheating by pretending to be another person or knowingly substituting one person for another.',
    'May extend to 5 years imprisonment or fine or both.',
    '2024-07-01'

    UNION ALL SELECT
    'Information Technology Act, 2000',
    '66',
    'Computer related offences',
    'Deals with dishonest or fraudulent commission of acts specified under section 43 of the IT Act.',
    'May extend to 3 years imprisonment or fine up to Rs. 5 lakh or both.',
    '2000-10-17'

    UNION ALL SELECT
    'Information Technology Act, 2000',
    '66C',
    'Punishment for identity theft',
    'Deals with fraudulent or dishonest use of another person’s electronic signature, password or unique identification feature.',
    'May extend to 3 years imprisonment and fine up to Rs. 1 lakh.',
    '2000-10-17'

    UNION ALL SELECT
    'Information Technology Act, 2000',
    '66D',
    'Punishment for cheating by personation by using computer resource',
    'Deals with cheating by personation using a communication device or computer resource.',
    'May extend to 3 years imprisonment and fine up to Rs. 1 lakh.',
    '2000-10-17'

    UNION ALL SELECT
    'Information Technology Act, 2000',
    '66E',
    'Punishment for violation of privacy',
    'Deals with capturing, publishing or transmitting images of private areas without consent in violation of privacy.',
    'May extend to 3 years imprisonment or fine up to Rs. 2 lakh or both.',
    '2000-10-17'

    UNION ALL SELECT
    'Information Technology Act, 2000',
    '67',
    'Punishment for publishing or transmitting obscene material in electronic form',
    'Deals with publishing or transmitting obscene material in electronic form.',
    'First conviction: up to 3 years imprisonment and fine up to Rs. 5 lakh; subsequent conviction: up to 5 years and fine up to Rs. 10 lakh.',
    '2000-10-17'

) AS s

INNER JOIN acts a
    ON a.act_name = s.act_name

WHERE NOT EXISTS
(
    SELECT 1
    FROM legal_provisions lp
    WHERE lp.act_name = s.act_name
      AND lp.section_number = s.section_number
      AND lp.effective_from = s.effective_from
);

SELECT
    act_name,
    section_number,
    section_title,
    effective_from
FROM legal_provisions
ORDER BY act_name, section_number;



INSERT INTO legal_provisions
(
    act_id,
    act_name,
    section_number,
    section_title,
    meaning,
    punishment,
    effective_from,
    is_active,
    created_at,
    updated_at
)
SELECT
    a.id,
    s.act_name,
    s.section_number,
    s.section_title,
    s.meaning,
    s.punishment,
    s.effective_from,
    1,
    NOW(),
    NOW()
FROM
(
    SELECT
    'Child and Adolescent Labour (Prohibition and Regulation) Act, 1986' AS act_name,
    '3' AS section_number,
    'Prohibition of employment of children in any occupation and process' AS section_title,
    'Prohibits employment of children in any occupation or process, subject to specified exceptions.' AS meaning,
    NULL AS punishment,
    '1993-05-26' AS effective_from

    UNION ALL SELECT
    'Child and Adolescent Labour (Prohibition and Regulation) Act, 1986',
    '3A',
    'Prohibition of employment of adolescents in certain hazardous occupations and processes',
    'Prohibits employment of adolescents in specified hazardous occupations and processes.',
    NULL,
    '2016-09-01'

    UNION ALL SELECT
    'Child and Adolescent Labour (Prohibition and Regulation) Act, 1986',
    '14',
    'Penalties',
    'Prescribes penalties for employing children or adolescents in contravention of the Act.',
    'For specified first offences, imprisonment from 6 months to 2 years or fine from Rs. 20,000 to Rs. 50,000 or both; enhanced punishment for subsequent offences.',
    '1993-05-26'

    UNION ALL SELECT
    'Child and Adolescent Labour (Prohibition and Regulation) Act, 1986',
    '14A',
    'Offences to be cognizable',
    'Makes specified employer offences under sections 3 and 3A cognizable.',
    NULL,
    '2016-09-01'

    UNION ALL SELECT
    'Sexual Harassment of Women at Workplace (Prevention, Prohibition and Redressal) Act, 2013',
    '3',
    'Prevention of sexual harassment',
    'Prohibits sexual harassment of women at workplaces and identifies circumstances that may constitute harassment.',
    NULL,
    '2013-12-09'

    UNION ALL SELECT
    'Sexual Harassment of Women at Workplace (Prevention, Prohibition and Redressal) Act, 2013',
    '4',
    'Constitution of Internal Complaints Committee',
    'Requires specified workplaces to constitute an Internal Complaints Committee.',
    NULL,
    '2013-12-09'

    UNION ALL SELECT
    'Sexual Harassment of Women at Workplace (Prevention, Prohibition and Redressal) Act, 2013',
    '9',
    'Complaint of sexual harassment',
    'Provides the procedure and time limit for filing a written complaint of workplace sexual harassment.',
    NULL,
    '2013-12-09'

    UNION ALL SELECT
    'Sexual Harassment of Women at Workplace (Prevention, Prohibition and Redressal) Act, 2013',
    '13',
    'Inquiry report',
    'Requires the Internal or Local Committee to submit its inquiry findings and recommendations.',
    NULL,
    '2013-12-09'

    UNION ALL SELECT
    'Sexual Harassment of Women at Workplace (Prevention, Prohibition and Redressal) Act, 2013',
    '18',
    'Appeal',
    'Provides the right to appeal against specified recommendations or actions under the Act.',
    NULL,
    '2013-12-09'

    UNION ALL SELECT
    'Sexual Harassment of Women at Workplace (Prevention, Prohibition and Redressal) Act, 2013',
    '19',
    'Duties of employer',
    'Requires employers to provide a safe working environment and support complaint inquiry and redressal.',
    NULL,
    '2013-12-09'

    UNION ALL SELECT
    'Chit Funds Act, 1982',
    '4',
    'Prohibition of chits not sanctioned or registered under the Act',
    'Prohibits commencing or conducting a chit without required government sanction and registration.',
    NULL,
    '1984-04-02'

    UNION ALL SELECT
    'Chit Funds Act, 1982',
    '76',
    'Penalties',
    'Prescribes punishment for contraventions of specified provisions of the Chit Funds Act.',
    'For specified contraventions, imprisonment up to 2 years or fine up to Rs. 5,000 or both.',
    '1984-04-02'

    UNION ALL SELECT
    'Chit Funds Act, 1982',
    '77',
    'Penalty for second and subsequent convictions',
    'Provides enhanced punishment for second and subsequent convictions under specified provisions.',
    'Imprisonment up to 2 years and fine.',
    '1984-04-02'

    UNION ALL SELECT
    'Payment and Settlement Systems Act, 2007',
    '25',
    'Dishonour of electronic funds transfer for insufficiency of funds',
    'Deals with dishonour of electronic funds transfers due to insufficient funds or amounts exceeding the agreed limit.',
    'Imprisonment up to 2 years or fine up to twice the transfer amount or both.',
    '2008-08-12'

    UNION ALL SELECT
    'Payment and Settlement Systems Act, 2007',
    '26',
    'Penalties',
    'Prescribes penalties for operating payment systems without authorisation and other specified contraventions.',
    'Punishment varies by subsection and may include imprisonment and substantial fines.',
    '2008-08-12'

    UNION ALL SELECT
    'Legal Metrology Act, 2009',
    '25',
    'Penalty for use of non-standard weight or measure',
    'Deals with using or keeping weights and measures that do not conform to prescribed standards.',
    'Fine and enhanced punishment for subsequent offences.',
    '2011-03-01'

    UNION ALL SELECT
    'Legal Metrology Act, 2009',
    '26',
    'Penalty for alteration of weight and measure',
    'Deals with tampering with or altering weights and measures with intent to deceive.',
    'Fine up to Rs. 50,000 for the specified offence; enhanced punishment for subsequent offences.',
    '2011-03-01'

    UNION ALL SELECT
    'Legal Metrology Act, 2009',
    '27',
    'Penalty for manufacture or sale of non-standard weight or measure',
    'Deals with manufacturing or selling weights and measures that do not conform to prescribed standards.',
    'Fine up to Rs. 20,000; enhanced punishment for subsequent offences.',
    '2011-03-01'

    UNION ALL SELECT
    'Bureau of Indian Standards Act, 2016',
    '29',
    'Penalty for contravention',
    'Prescribes penalties for specified violations relating to standard marks and certification requirements.',
    'Fine up to Rs. 5 lakh for specified contraventions; other violations may attract imprisonment and additional fines.',
    '2017-10-12'

) AS s

INNER JOIN acts a
    ON a.act_name = s.act_name

WHERE NOT EXISTS
(
    SELECT 1
    FROM legal_provisions lp
    WHERE lp.act_name = s.act_name
      AND lp.section_number = s.section_number
);




INSERT INTO legal_provisions
(
    act_id, act_name, section_number, section_title,
    meaning, punishment, effective_from, is_active
)
SELECT
    a.id,
    a.act_name,
    s.section_number,
    s.section_title,
    s.meaning,
    s.punishment,
    '2024-07-01',
    1
FROM acts a
JOIN (
    SELECT
        '106' AS section_number,
        'Causing death by negligence' AS section_title,
        'Causing death by a rash or negligent act not amounting to culpable homicide.' AS meaning,
        'Imprisonment up to 5 years and fine. For a registered medical practitioner performing a medical procedure, imprisonment up to 2 years and fine. Section 106(2) has a separate provision for rash and negligent driving.' AS punishment

    UNION ALL SELECT
        '114',
        'Hurt',
        'Causing bodily pain, disease or infirmity to any person.',
        NULL

    UNION ALL SELECT
        '115',
        'Voluntarily causing hurt',
        'Intentionally or knowingly causing bodily pain, disease or infirmity to another person.',
        'Imprisonment up to 1 year, or fine up to Rs. 10,000, or both.'

    UNION ALL SELECT
        '130',
        'Assault',
        'Making a gesture or preparation intending or knowing it likely that such gesture or preparation will cause a person present to apprehend that criminal force is about to be used against them.',
        NULL

    UNION ALL SELECT
        '131',
        'Punishment for assault or criminal force otherwise than on grave provocation',
        'Using assault or criminal force against a person otherwise than on grave provocation.',
        'Imprisonment up to 3 months, or fine up to Rs. 1,000, or both.'

    UNION ALL SELECT
        '137',
        'Kidnapping',
        'Kidnapping a person from India or from lawful guardianship as defined under the Bharatiya Nyaya Sanhita.',
        'Imprisonment up to 7 years and fine.'
) s
WHERE a.id = 1
AND NOT EXISTS (
    SELECT 1
    FROM legal_provisions lp
    WHERE lp.act_id = a.id
      AND lp.section_number = s.section_number
);


INSERT INTO crime_type_legal_provisions
(
    crime_type_id,
    legal_provision_id,
    is_active,
    created_at
)
SELECT
    ct.id,
    lp.id,
    1,
    CURRENT_TIMESTAMP
FROM (
    SELECT 1 AS crime_type_id, 1 AS act_id, '103' AS section_number
    UNION ALL SELECT 2, 1, '109'
    UNION ALL SELECT 3, 1, '304'
    UNION ALL SELECT 4, 1, '303'
    UNION ALL SELECT 4, 1, '305'
    UNION ALL SELECT 4, 1, '307'
    UNION ALL SELECT 5, 1, '106'
    UNION ALL SELECT 6, 1, '309'
    UNION ALL SELECT 7, 1, '310'
    UNION ALL SELECT 8, 1, '308'
    UNION ALL SELECT 9, 1, '137'
    UNION ALL SELECT 10, 1, '130'
    UNION ALL SELECT 10, 1, '131'
    UNION ALL SELECT 11, 1, '114'
    UNION ALL SELECT 11, 1, '115'
    UNION ALL SELECT 12, 1, '318'
    UNION ALL SELECT 12, 1, '319'
    UNION ALL SELECT 12, 4, '66D'
    UNION ALL SELECT 13, 4, '66'
    UNION ALL SELECT 13, 4, '66C'
    UNION ALL SELECT 13, 4, '66D'
    UNION ALL SELECT 13, 4, '66E'
    UNION ALL SELECT 13, 4, '67'
) m
JOIN crime_types ct
    ON ct.id = m.crime_type_id
JOIN legal_provisions lp
    ON lp.act_id = m.act_id
   AND lp.section_number = m.section_number
WHERE NOT EXISTS (
    SELECT 1
    FROM crime_type_legal_provisions existing
    WHERE existing.crime_type_id = ct.id
      AND existing.legal_provision_id = lp.id
);
SELECT
    ct.id AS crime_type_id,
    ct.crime_category,
    ct.crime_type,
    COUNT(cpl.legal_provision_id) AS mapped_provisions
FROM crime_types ct
LEFT JOIN crime_type_legal_provisions cpl
    ON cpl.crime_type_id = ct.id
   AND cpl.is_active = 1
GROUP BY ct.id, ct.crime_category, ct.crime_type
ORDER BY ct.id;

SELECT
    ct.crime_type,
    lp.act_name,
    lp.section_number,
    lp.section_title
FROM crime_type_legal_provisions cpl
JOIN crime_types ct
    ON ct.id = cpl.crime_type_id
JOIN legal_provisions lp
    ON lp.id = cpl.legal_provision_id
WHERE cpl.is_active = 1
ORDER BY ct.crime_type, lp.act_name, lp.section_number;



START TRANSACTION;

INSERT INTO crime_type_legal_provisions
(
    crime_type_id,
    legal_provision_id,
    is_active,
    created_at
)

SELECT
    ct.id,
    lp.id,
    1,
    CURRENT_TIMESTAMP

FROM
(
    /* VIOLENT CRIMES */

    SELECT 'Murder' AS crime_type,
           'Bharatiya Nyaya Sanhita, 2023' AS act_name,
           '103' AS section_number

    UNION ALL SELECT 'Attempt to Murder',
           'Bharatiya Nyaya Sanhita, 2023', '109'

    UNION ALL SELECT 'Death by Negligence',
           'Bharatiya Nyaya Sanhita, 2023', '106'

    UNION ALL SELECT 'Kidnapping',
           'Bharatiya Nyaya Sanhita, 2023', '137'

    UNION ALL SELECT 'Assault',
           'Bharatiya Nyaya Sanhita, 2023', '130'

    UNION ALL SELECT 'Assault',
           'Bharatiya Nyaya Sanhita, 2023', '131'

    UNION ALL SELECT 'Hurt',
           'Bharatiya Nyaya Sanhita, 2023', '114'

    UNION ALL SELECT 'Hurt',
           'Bharatiya Nyaya Sanhita, 2023', '115'


    /* PROPERTY CRIMES */

    UNION ALL SELECT 'Snatching',
           'Bharatiya Nyaya Sanhita, 2023', '304'

    UNION ALL SELECT 'Theft',
           'Bharatiya Nyaya Sanhita, 2023', '303'

    UNION ALL SELECT 'Theft',
           'Bharatiya Nyaya Sanhita, 2023', '305'

    UNION ALL SELECT 'Theft',
           'Bharatiya Nyaya Sanhita, 2023', '307'

    UNION ALL SELECT 'Robbery',
           'Bharatiya Nyaya Sanhita, 2023', '309'

    UNION ALL SELECT 'Dacoity',
           'Bharatiya Nyaya Sanhita, 2023', '310'

    UNION ALL SELECT 'Extortion',
           'Bharatiya Nyaya Sanhita, 2023', '308'

    UNION ALL SELECT 'Cheating',
           'Bharatiya Nyaya Sanhita, 2023', '318'

    UNION ALL SELECT 'Cheating',
           'Bharatiya Nyaya Sanhita, 2023', '319'

    UNION ALL SELECT 'Cheating',
           'Information Technology Act, 2000', '66D'


    /* CYBER CRIMES */

    UNION ALL SELECT 'Cybercrime',
           'Information Technology Act, 2000', '66'

    UNION ALL SELECT 'Cybercrime',
           'Information Technology Act, 2000', '66C'

    UNION ALL SELECT 'Cybercrime',
           'Information Technology Act, 2000', '66D'

    UNION ALL SELECT 'Cybercrime',
           'Information Technology Act, 2000', '66E'

    UNION ALL SELECT 'Cybercrime',
           'Information Technology Act, 2000', '67'

) AS mapping

INNER JOIN crime_types ct
    ON ct.crime_type = mapping.crime_type

INNER JOIN legal_provisions lp
    ON lp.act_name = mapping.act_name
   AND lp.section_number = mapping.section_number
   AND lp.is_active = 1

WHERE NOT EXISTS
(
    SELECT 1
    FROM crime_type_legal_provisions existing
    WHERE existing.crime_type_id = ct.id
      AND existing.legal_provision_id = lp.id
);

COMMIT;


SELECT
    ct.id,
    ct.crime_category,
    ct.crime_type,
    COUNT(cpl.legal_provision_id) AS mapped_provisions
FROM crime_types ct
LEFT JOIN crime_type_legal_provisions cpl
    ON cpl.crime_type_id = ct.id
   AND cpl.is_active = 1
GROUP BY
    ct.id,
    ct.crime_category,
    ct.crime_type
ORDER BY ct.id;


SELECT
    ct.crime_category,
    ct.crime_type,
    lp.act_name,
    lp.section_number,
    lp.section_title
FROM crime_type_legal_provisions cpl
INNER JOIN crime_types ct
    ON ct.id = cpl.crime_type_id
INNER JOIN legal_provisions lp
    ON lp.id = cpl.legal_provision_id
WHERE cpl.is_active = 1
ORDER BY
    ct.crime_category,
    ct.crime_type,
    lp.act_name,
    lp.section_number;
    
    
    
    SELECT
    ct.crime_category,
    ct.crime_type,
    COUNT(DISTINCT cpl.legal_provision_id) AS total_provisions,
    GROUP_CONCAT(
        DISTINCT CONCAT(lp.act_name, ' - Section ', lp.section_number)
        ORDER BY lp.act_name, lp.section_number
        SEPARATOR '\n'
    ) AS mapped_sections
FROM crime_types ct
LEFT JOIN crime_type_legal_provisions cpl
    ON cpl.crime_type_id = ct.id
   AND cpl.is_active = 1
LEFT JOIN legal_provisions lp
    ON lp.id = cpl.legal_provision_id
   AND lp.is_active = 1

