export function stripAadhaarPrefix(raw: string): string {
  return raw
    .trim()
    .replace(/^TEST-AADHAAR-/i, "")
    .replace(/[\s-]/g, "");
}

export function analyzeAadhaarInput(raw: string): {
  stripped: string;
  digitsOnly: string;
  hasNonDigits: boolean;
  isValid: boolean;
  statusMessage: string;
} {
  const stripped = stripAadhaarPrefix(raw);
  const digitsOnly = stripped.replace(/\D/g, "");
  const hasNonDigits = stripped.length > 0 && /\D/.test(stripped);
  const isValid = /^\d{12}$/.test(stripped);

  let statusMessage = "Enter 12-digit Aadhaar number (or upload Aadhaar to auto-fill)";
  if (isValid) {
    statusMessage = "12 digits verified";
  } else if (hasNonDigits) {
    statusMessage = `Only numeric digits allowed (${digitsOnly.length}/12 digits; remove letters/symbols)`;
  } else if (stripped.length > 0) {
    statusMessage = `Must contain 12 digits (${digitsOnly.length}/12)`;
  }

  return { stripped, digitsOnly, hasNonDigits, isValid, statusMessage };
}

export function normalizeAadhaarDigits(raw: string): string {
  return stripAadhaarPrefix(raw);
}

export function isValid12DigitAadhaar(raw: string): boolean {
  return analyzeAadhaarInput(raw).isValid;
}

export function normalizePanValue(raw: string): string {
  return raw
    .trim()
    .replace(/^TEST-PAN-/i, "")
    .toUpperCase();
}

export function isValidPanFormat(raw: string): boolean {
  return /^[A-Z]{5}[0-9]{4}[A-Z]$/.test(normalizePanValue(raw));
}

export function normalizeNameSpelling(name: string): string {
  return name.trim().replace(/\s+/g, " ").toLowerCase();
}

export function validateLoanClientInputs(params: {
  applicantName: string;
  panNumber: string;
  aadhaarNumber: string;
  monthlyIncome?: string;
  requestedAmount?: string;
  tenureMonths?: string;
  docNotes?: string;
}): string[] {
  const errors: string[] = [];

  if (!params.applicantName.trim()) {
    errors.push("Applicant Full Name is required.");
  }

  if (!params.panNumber.trim()) {
    errors.push("PAN Number is required.");
  } else if (!isValidPanFormat(params.panNumber)) {
    errors.push(
      "PAN number must match 10-character format (e.g. ABCDE1234F or TEST-PAN-ABCDE1234F)."
    );
  }

  const aadhaarInfo = analyzeAadhaarInput(params.aadhaarNumber);
  if (!aadhaarInfo.stripped) {
    errors.push("Aadhaar Number (12 digits) is required.");
  } else if (!aadhaarInfo.isValid) {
    errors.push(
      aadhaarInfo.hasNonDigits
        ? "Aadhaar number must contain only 12 numeric digits (letters or symbols are invalid)."
        : `Aadhaar number must contain exactly 12 digits (currently ${aadhaarInfo.digitsOnly.length}).`
    );
  }

  if (params.monthlyIncome !== undefined) {
    const inc = Number(params.monthlyIncome);
    if (!params.monthlyIncome.trim() || Number.isNaN(inc) || inc <= 0) {
      errors.push("Monthly Income (INR) is required.");
    }
  }

  if (params.requestedAmount !== undefined) {
    const amt = Number(params.requestedAmount);
    if (!params.requestedAmount.trim() || Number.isNaN(amt) || amt <= 0) {
      errors.push("Requested Loan Amount (INR) is required.");
    }
  }

  if (params.tenureMonths !== undefined) {
    const ten = Number(params.tenureMonths);
    if (!params.tenureMonths.trim() || Number.isNaN(ten) || ten < 3) {
      errors.push("Tenure (Months) must be at least 3 months.");
    }
  }

  const notes = (params.docNotes || "").trim();
  if (notes && params.applicantName.trim()) {
    const nameMatch = notes.match(
      /(?:applicant(?:\s*name)?|employee(?:\s*name)?|account\s*holder|name)\s*[:-]\s*([A-Za-z][A-Za-z\s.]{1,80})/i
    );
    if (nameMatch) {
      const docName = nameMatch[1].split("|")[0].trim();
      if (
        docName &&
        normalizeNameSpelling(docName) !== normalizeNameSpelling(params.applicantName)
      ) {
        errors.push(
          `Name spelling mismatch: document shows '${docName}' vs applicant '${params.applicantName}'. All documents (Aadhaar, PAN, Salary Slip, Bank Statement) must have the exact same spelling.`
        );
      }
    }

    const panMatch = notes.match(
      /(?:TEST-PAN-[A-Z]{5}[0-9]{4}[A-Z]|[A-Z]{5}[0-9]{4}[A-Z])/i
    );
    if (
      panMatch &&
      params.panNumber.trim() &&
      normalizePanValue(panMatch[0]) !== normalizePanValue(params.panNumber)
    ) {
      errors.push(
        "PAN number in document notes does not match the applicant's declared PAN number."
      );
    }

    const aadhaarFieldMatch = notes.match(
      /(?:aadhaar(?:\s*(?:no|number|id))?\s*[:-]\s*([^\r\n|]{4,40})|TEST-AADHAAR-[0-9-]+|\b[0-9]{4}[\s-]?[0-9]{4}[\s-]?[0-9]{4}\b)/i
    );
    if (aadhaarFieldMatch) {
      const rawDocAadhaar = (
        aadhaarFieldMatch[1] || aadhaarFieldMatch[0]
      ).trim();
      const docInfo = analyzeAadhaarInput(rawDocAadhaar);
      if (!docInfo.isValid) {
        errors.push(
          `Aadhaar number in document must contain exactly 12 digits (found ${docInfo.digitsOnly.length}).`
        );
      } else if (aadhaarInfo.isValid && docInfo.digitsOnly !== aadhaarInfo.digitsOnly) {
        errors.push(
          "Aadhaar number in document does not match the applicant's declared Aadhaar number."
        );
      }
    }
  }

  return errors;
}

export function extractApiErrorMessage(err: unknown, fallback: string): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response
    ?.data?.detail;
  if (typeof detail === "string" && detail.trim()) {
    return detail;
  }
  if (err instanceof Error && err.message) {
    return err.message;
  }
  return fallback;
}
