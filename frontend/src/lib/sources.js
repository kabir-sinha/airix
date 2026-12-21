// Source lines for numbered charts and tables.
export const COLLECTION = "22,320 quotes from the demonstration panel (airline site and OTA) and 22,320 collected from the AIRIX Fare Lab test site; both are demonstration data.";
export const withWeights = (weightSource) =>
  `${COLLECTION} Route weights from ${weightSource || "DGCA city-pair passenger traffic"}.`;
export const MODEL = "AIRIX recovery test against the true index of the demonstration-data model (simulated).";
