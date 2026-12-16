"""Synthetic multi-language legacy codebase (Java + COBOL + PL/SQL + partial docs) for live demo."""

from typing import Any

SAMPLE_REPO_FILES: dict[str, str] = {
    "README.md": """# CoreBank Legacy Settlement & Billing Suite

Partial legacy documentation (last updated 2018).
Covers batch settlement reconciliation, customer fee posting, and loan installment billing.

## Known Modules
- `java/SettlementService.java` - Orchestrates EOD settlement flow
- `cobol/BILLCALC.cbl` - Mainframe interest & late-fee calculation
- `plsql/PKG_SETTLEMENT.sql` - Core ledger posting package (undocumented!)
""",
    "java/com/corebank/settlement/SettlementService.java": """package com.corebank.settlement;

import java.math.BigDecimal;
import java.sql.CallableStatement;
import java.sql.Connection;
import java.util.List;
import com.corebank.settlement.AccountRepository;
import com.corebank.settlement.BatchBridge;

/**
 * Legacy EOD settlement coordinator bridging mainframe COBOL billing totals
 * with Oracle PL/SQL ledger posting packages.
 */
public class SettlementService {
    private static final String DB_URL = "jdbc:oracle:thin:svc_settle/DemoPass#2019@10.24.18.9:1521:COREPRD";
    private final AccountRepository accountRepository;
    private final BatchBridge batchBridge;

    public SettlementService(AccountRepository accountRepository, BatchBridge batchBridge) {
        this.accountRepository = accountRepository;
        this.batchBridge = batchBridge;
    }

    public SettlementResult runEndOfDaySettlement(String batchDate, List<String> accountIds) throws Exception {
        BigDecimal totalPosted = BigDecimal.ZERO;
        List<AccountBalance> balances = accountRepository.fetchActiveBalances(accountIds);
        for (AccountBalance bal : balances) {
            BigDecimal penalty = batchBridge.invokeCobolBillCalc(bal.getAccountId(), bal.getOverdueDays(), bal.getPrincipal());
            totalPosted = totalPosted.add(postToOracleLedger(bal.getAccountId(), penalty, batchDate));
        }
        return new SettlementResult(batchDate, balances.size(), totalPosted);
    }

    public BigDecimal postToOracleLedger(String accountId, BigDecimal feeAmount, String batchDate) throws Exception {
        try (Connection conn = accountRepository.openConnection(DB_URL);
             CallableStatement cs = conn.prepareCall("{call PKG_SETTLEMENT.POST_DAILY_FEE(?, ?, ?, ?)}")) {
            cs.setString(1, accountId);
            cs.setBigDecimal(2, feeAmount);
            cs.setString(3, batchDate);
            cs.registerOutParameter(4, java.sql.Types.NUMERIC);
            cs.execute();
            return cs.getBigDecimal(4);
        }
    }
}
""",
    "java/com/corebank/settlement/AccountRepository.java": """package com.corebank.settlement;

import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.util.ArrayList;
import java.util.List;

public class AccountRepository {
    public Connection openConnection(String jdbcUrl) throws Exception {
        return DriverManager.getConnection(jdbcUrl);
    }

    public List<AccountBalance> fetchActiveBalances(List<String> accountIds) throws Exception {
        String sql = "SELECT ACCOUNT_ID, PRINCIPAL_AMT, OVERDUE_DAYS, STATUS FROM CORE_ACCOUNTS WHERE STATUS = 'ACTIVE'";
        List<AccountBalance> out = new ArrayList<>();
        try (Connection conn = openConnection("jdbc:oracle:thin:@10.24.18.9:1521:COREPRD");
             PreparedStatement ps = conn.prepareStatement(sql);
             ResultSet rs = ps.executeQuery()) {
            while (rs.next()) {
                out.add(new AccountBalance(
                    rs.getString("ACCOUNT_ID"),
                    rs.getBigDecimal("PRINCIPAL_AMT"),
                    rs.getInt("OVERDUE_DAYS")
                ));
            }
        }
        return out;
    }

    public void updateLastSettledDate(String accountId, String batchDate) throws Exception {
        String sql = "UPDATE CORE_ACCOUNTS SET LAST_SETTLED_DT = ? WHERE ACCOUNT_ID = ?";
        try (Connection conn = openConnection("jdbc:oracle:thin:@10.24.18.9:1521:COREPRD");
             PreparedStatement ps = conn.prepareStatement(sql)) {
            ps.setString(1, batchDate);
            ps.setString(2, accountId);
            ps.executeUpdate();
        }
    }
}
""",
    "java/com/corebank/settlement/BatchBridge.java": """package com.corebank.settlement;

import java.math.BigDecimal;

public class BatchBridge {
    // Dispatches fee payload to COBOL BILLCALC program over MQ gateway
    public BigDecimal invokeCobolBillCalc(String accountId, int overdueDays, BigDecimal principal) {
        if (overdueDays <= 0 || principal == null) {
            return BigDecimal.ZERO;
        }
        // Fallback mirror for gateway outage; primary path invokes CICS BILLCALC
        BigDecimal rate = overdueDays > 30 ? new BigDecimal("0.025") : new BigDecimal("0.012");
        return principal.multiply(rate);
    }
}
""",
    "cobol/BILLCALC.cbl": """       IDENTIFICATION DIVISION.
       PROGRAM-ID. BILLCALC.
       AUTHOR. LEGACY-MAINFRAME-TEAM.
      * Calculates monthly installment penalty and writes audit rows.
       ENVIRONMENT DIVISION.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       COPY CUSTACCT.
       01 WS-CALC-FIELDS.
          05 WS-BASE-RATE         PIC 9V999 VALUE 0.012.
          05 WS-PENALTY-RATE      PIC 9V999 VALUE 0.025.
          05 WS-LATE-FEE          PIC 9(9)V99 VALUE ZEROS.
          05 WS-RETURN-STATUS     PIC X(2) VALUE '00'.
       PROCEDURE DIVISION.
       0000-MAIN-CONTROL.
           PERFORM 1000-VALIDATE-ACCOUNT
           IF WS-RETURN-STATUS = '00'
               PERFORM 2000-COMPUTE-PENALTY
               PERFORM 3000-RECORD-BILLING
           END-IF
           STOP RUN.

       1000-VALIDATE-ACCOUNT.
           EXEC SQL
               SELECT ACCOUNT_STATUS, PRINCIPAL_BAL
               INTO :CUST-STATUS, :CUST-PRINCIPAL
               FROM CORE_ACCOUNTS
               WHERE ACCOUNT_ID = :CUST-ACCT-ID
           END-EXEC
           IF CUST-STATUS NOT = 'ACTIVE'
               MOVE '12' TO WS-RETURN-STATUS
           END-IF.

       2000-COMPUTE-PENALTY.
           IF CUST-OVERDUE-DAYS > 30
               COMPUTE WS-LATE-FEE = CUST-PRINCIPAL * WS-PENALTY-RATE
           ELSE
               COMPUTE WS-LATE-FEE = CUST-PRINCIPAL * WS-BASE-RATE
           END-IF
           CALL 'AUDITLOG' USING CUST-ACCT-ID WS-LATE-FEE.

       3000-RECORD-BILLING.
           EXEC SQL
               INSERT INTO BILLING_FEE_LOG (ACCOUNT_ID, FEE_AMOUNT, CREATED_AT)
               VALUES (:CUST-ACCT-ID, :WS-LATE-FEE, SYSDATE)
           END-EXEC.
""",
    "cobol/AUDITLOG.cbl": """       IDENTIFICATION DIVISION.
       PROGRAM-ID. AUDITLOG.
       AUTHOR. PLATFORM-OPS.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-AUDIT-MSG            PIC X(80).
       LINKAGE SECTION.
       01 LK-ACCT-ID              PIC X(16).
       01 LK-FEE-AMT              PIC 9(9)V99.
       PROCEDURE DIVISION USING LK-ACCT-ID LK-FEE-AMT.
       0000-WRITE-AUDIT.
           EXEC SQL
               INSERT INTO SETTLEMENT_AUDIT_TRAIL (ACCOUNT_ID, AMOUNT, EVENT_TYPE)
               VALUES (:LK-ACCT-ID, :LK-FEE-AMT, 'COBOL_FEE_CALC')
           END-EXEC
           GOBACK.
""",
    "cobol/CUSTACCT.cpy": """      * Customer Account Copybook shared across BILLCALC and Batch Jobs
       01 CUST-ACCOUNT-RECORD.
          05 CUST-ACCT-ID          PIC X(16).
          05 CUST-STATUS           PIC X(10).
          05 CUST-PRINCIPAL        PIC 9(11)V99.
          05 CUST-OVERDUE-DAYS     PIC 9(4).
""",
    "plsql/PKG_SETTLEMENT.sql": """CREATE OR REPLACE PACKAGE PKG_SETTLEMENT AS
    PROCEDURE POST_DAILY_FEE(
        p_account_id IN VARCHAR2,
        p_fee_amount IN NUMBER,
        p_batch_date IN VARCHAR2,
        p_posted_amt OUT NUMBER
    );
    FUNCTION GET_OUTSTANDING_FEE(p_account_id IN VARCHAR2) RETURN NUMBER;
END PKG_SETTLEMENT;
/

CREATE OR REPLACE PACKAGE BODY PKG_SETTLEMENT AS
    PROCEDURE POST_DAILY_FEE(
        p_account_id IN VARCHAR2,
        p_fee_amount IN NUMBER,
        p_batch_date IN VARCHAR2,
        p_posted_amt OUT NUMBER
    ) IS
        v_capped_fee NUMBER := 0;
        CURSOR c_limit IS
            SELECT MAX_DAILY_FEE FROM PRODUCT_FEE_RULES WHERE ACTIVE_FLAG = 'Y';
        v_max_fee NUMBER := 5000;
    BEGIN
        OPEN c_limit;
        FETCH c_limit INTO v_max_fee;
        CLOSE c_limit;

        v_capped_fee := LEAST(NVL(p_fee_amount, 0), NVL(v_max_fee, 5000));

        INSERT INTO LEDGER_POSTINGS (ACCOUNT_ID, POSTING_DATE, FEE_AMOUNT, SOURCE_SYSTEM)
        VALUES (p_account_id, TO_DATE(p_batch_date, 'YYYY-MM-DD'), v_capped_fee, 'EOD_JAVA_COBOL');

        UPDATE CORE_ACCOUNTS
           SET TOTAL_FEE_DUE = NVL(TOTAL_FEE_DUE, 0) + v_capped_fee
         WHERE ACCOUNT_ID = p_account_id;

        p_posted_amt := v_capped_fee;
    EXCEPTION
        WHEN NO_DATA_FOUND THEN
            p_posted_amt := 0;
        WHEN OTHERS THEN
            PKG_NOTIFY.LOG_ALERT('POST_DAILY_FEE_ERR', SQLERRM);
            RAISE;
    END POST_DAILY_FEE;

    FUNCTION GET_OUTSTANDING_FEE(p_account_id IN VARCHAR2) RETURN NUMBER IS
        v_total NUMBER := 0;
    BEGIN
        SELECT NVL(TOTAL_FEE_DUE, 0)
          INTO v_total
          FROM CORE_ACCOUNTS
         WHERE ACCOUNT_ID = p_account_id;
        RETURN v_total;
    END GET_OUTSTANDING_FEE;
END PKG_SETTLEMENT;
/
""",
    "plsql/PKG_NOTIFY.sql": """CREATE OR REPLACE PACKAGE PKG_NOTIFY AS
    PROCEDURE LOG_ALERT(p_code IN VARCHAR2, p_message IN VARCHAR2);
END PKG_NOTIFY;
/

CREATE OR REPLACE PACKAGE BODY PKG_NOTIFY AS
    PROCEDURE LOG_ALERT(p_code IN VARCHAR2, p_message IN VARCHAR2) IS
    BEGIN
        INSERT INTO OPS_ALERT_LOG (ALERT_CODE, ALERT_MSG, LOGGED_AT)
        VALUES (p_code, SUBSTR(p_message, 1, 500), SYSTIMESTAMP);
    END LOG_ALERT;
END PKG_NOTIFY;
/
""",
}

SAMPLE_COMMIT_HISTORY: list[dict[str, Any]] = [
    {
        "commit": "a81f4c2",
        "author": "R. Kulkarni (Legacy Support)",
        "date": "2026-10-14",
        "message": "Cap daily penalty in PKG_SETTLEMENT using PRODUCT_FEE_RULES",
        "files_changed": ["plsql/PKG_SETTLEMENT.sql"],
    },
    {
        "commit": "7e92d10",
        "author": "M. Chen (Java Migration)",
        "date": "2026-09-22",
        "message": "Add MQ fallback threshold logic in BatchBridge and update AccountRepository",
        "files_changed": [
            "java/com/corebank/settlement/BatchBridge.java",
            "java/com/corebank/settlement/AccountRepository.java",
        ],
    },
    {
        "commit": "3c4b19a",
        "author": "S. Iyer (Mainframe)",
        "date": "2026-08-03",
        "message": "Emit AUDITLOG events from BILLCALC after 30-day overdue check",
        "files_changed": ["cobol/BILLCALC.cbl", "cobol/AUDITLOG.cbl"],
    },
    {
        "commit": "19d0f02",
        "author": "R. Kulkarni (Legacy Support)",
        "date": "2026-05-11",
        "message": "Wire SettlementService CallableStatement to PKG_SETTLEMENT.POST_DAILY_FEE",
        "files_changed": ["java/com/corebank/settlement/SettlementService.java"],
    },
]
