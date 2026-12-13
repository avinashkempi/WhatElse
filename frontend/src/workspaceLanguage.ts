export const workspaceLanguages = ["kn-IN", "en-IN", "hi-IN"] as const;

export function wording(language?: string) {
  return (english: string, kannada: string, hindi: string) =>
    language === "kn-IN" ? kannada : language === "hi-IN" ? hindi : english;
}

const fields: Record<string, [string, string]> = {
  property: ["ಆಸ್ತಿ", "संपत्ति"], location: ["ಸ್ಥಳ", "स्थान"], area: ["ವಿಸ್ತೀರ್ಣ", "क्षेत्रफल"],
  budget: ["ಬಜೆಟ್", "बजट"], materials: ["ಸಾಮಗ್ರಿ", "सामग्री"], labour: ["ಕೂಲಿ", "मज़दूरी"],
  timeline: ["ಅವಧಿ", "समय सीमा"], legal: ["ದಾಖಲೆ ಮತ್ತು ಅನುಮತಿ", "दस्तावेज़ और अनुमति"],
  exclusions: ["ಕೆಲಸದ ವ್ಯಾಪ್ತಿ", "काम का दायरा"], payment: ["ಪಾವತಿ", "भुगतान"],
  details: ["ವಿವರಗಳು", "विवरण"], costs: ["ವೆಚ್ಚಗಳು", "खर्च"], observations: ["ಟಿಪ್ಪಣಿಗಳು", "टिप्पणियाँ"],
  availability: ["ಲಭ್ಯತೆ", "उपलब्धता"], price: ["ಬೆಲೆ", "कीमत"], goal: ["ಗುರಿ", "लक्ष्य"],
  owners: ["ಜವಾಬ್ದಾರಿ", "ज़िम्मेदारी"], deliverables: ["ನೀಡಬೇಕಾದ ಕೆಲಸ", "सौंपे जाने वाले काम"],
  acceptance: ["ಅನುಮೋದನೆ", "मंज़ूरी"], revisions: ["ತಿದ್ದುಪಡಿಗಳು", "संशोधन"],
  support: ["ಬೆಂಬಲ", "सहायता"], client_inputs: ["ಗ್ರಾಹಕರ ಮಾಹಿತಿ", "ग्राहक की जानकारी"],
  technology: ["ತಂತ್ರಜ್ಞಾನ", "तकनीक"],
};

export function fieldName(field: string, language?: string) {
  return fields[field] ? wording(language)(field, ...fields[field]) : field;
}
