-- Source-owned General Court data, independent of editorial and testimony tables.
CREATE TABLE IF NOT EXISTS d1_committees (
  committeeid INTEGER PRIMARY KEY, committeecode TEXT, longname TEXT, committeename TEXT,
  committeeabbreviation TEXT, committeelocation TEXT, committeephone TEXT, oldcommitteesecretary TEXT,
  activecommittee INTEGER, committeeresearcher TEXT, committeesecretary TEXT,
  committeeaideemailaddress TEXT, committeeemailaddress TEXT, database_name TEXT
);
CREATE TABLE IF NOT EXISTS d1_docket (
  sessionyear INTEGER NOT NULL, legislationid INTEGER NOT NULL, statusorder INTEGER NOT NULL,
  legislativebody TEXT NOT NULL, lsr INTEGER, expandedbillno TEXT, statusdate TEXT,
  condensedbillno TEXT, description TEXT, database_name TEXT, orderdate TEXT,
  PRIMARY KEY (sessionyear, legislationid, statusorder, legislativebody)
);
CREATE INDEX IF NOT EXISTS idx_d1_docket_bill ON d1_docket (sessionyear, legislationid);
CREATE TABLE IF NOT EXISTS d1_sponsors (
  sessionyear INTEGER NOT NULL, legislationid INTEGER NOT NULL, personid INTEGER NOT NULL,
  lsr INTEGER, lsrsequenceno INTEGER, employeeno TEXT, primesponsor INTEGER,
  signedoff INTEGER, username TEXT, datemodified INTEGER, sponsorwithdrawn INTEGER,
  PRIMARY KEY (sessionyear, legislationid, personid)
);
CREATE INDEX IF NOT EXISTS idx_d1_sponsors_person ON d1_sponsors (personid);
