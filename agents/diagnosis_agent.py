def run(evidence):
    failures = evidence.get("failures", [])
    return {
        "agent": "Failure Diagnosis",
        "status": "failed_release" if failures else "no_failure",
        "observed_failure": failures,
        "root_cause": evidence.get("root_cause", "Mandatory validation evidence failed."),
        "affected_stage": evidence.get("stage", "validation"),
        "recommended_action": "Block promotion and inspect the recorded test or verification result.",
        "supporting_evidence": evidence,
    }
