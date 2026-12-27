package com.shuxuetiku.billing.entity;

import jakarta.persistence.AttributeConverter;
import jakarta.persistence.Column;
import jakarta.persistence.Convert;
import jakarta.persistence.Converter;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Index;
import jakarta.persistence.PrePersist;
import jakarta.persistence.Table;

import java.math.BigDecimal;
import java.time.LocalDateTime;
import java.util.Locale;

/**
 * 扣费 / 充值流水（对应 backend/sql/wallet.sql 的 wallet_ledger 表）。
 *
 * <p>amount = quantity × unitPrice，正数入账、负数扣费；每一次消耗一条记录，
 * 可按账户、计费项、关联对象与日期出明细。
 *
 * <p>幂等：DDL 中有部分唯一索引 (wallet_id, request_id) WHERE request_id IS NOT NULL，
 * 同一请求只会扣一次，JPA 层无需重复声明。
 */
@Entity
@Table(
        name = "wallet_ledger",
        indexes = {
                @Index(name = "idx_ledger_wallet_time", columnList = "wallet_id,created_at"),
                @Index(name = "idx_ledger_item_time", columnList = "item_code,created_at"),
                @Index(name = "idx_ledger_related", columnList = "related_type,related_id")
        }
)
public class WalletLedger {

    /** 流水类型 */
    public enum EntryType {
        /** 充值入账 */
        RECHARGE,
        /** 消费扣费（amount 为负） */
        CONSUME,
        /** 退回 */
        REFUND,
        /** 人工调整 */
        ADJUST
    }

    /** 数据库存小写（recharge / consume / refund / adjust） */
    @Converter
    public static class EntryTypeConverter implements AttributeConverter<EntryType, String> {
        @Override
        public String convertToDatabaseColumn(EntryType attribute) {
            return attribute == null ? null : attribute.name().toLowerCase(Locale.ROOT);
        }

        @Override
        public EntryType convertToEntityAttribute(String dbData) {
            return dbData == null ? null : EntryType.valueOf(dbData.toUpperCase(Locale.ROOT));
        }
    }

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "wallet_id", nullable = false)
    private Long walletId;

    @Convert(converter = EntryTypeConverter.class)
    @Column(name = "entry_type", nullable = false, length = 16)
    private EntryType entryType;

    /**
     * 计费项：ai_analysis / ai_grade / ai_variant / teacher_grade /
     * assignment_publish / import_question / export_pdf /
     * export_answer_sheet / export_blueprint / export_report / storage_overage
     */
    @Column(name = "item_code", length = 32)
    private String itemCode;

    /** 数量：次数 / 份 / 题 / GB·月 */
    @Column(name = "quantity", nullable = false, precision = 12, scale = 3)
    private BigDecimal quantity = BigDecimal.ONE;

    /** 成交单价，按版本取值后固化，便于对账 */
    @Column(name = "unit_price", nullable = false, precision = 12, scale = 4)
    private BigDecimal unitPrice = BigDecimal.ZERO;

    /** 实际金额，消费为负 */
    @Column(name = "amount", nullable = false, precision = 14, scale = 4)
    private BigDecimal amount = BigDecimal.ZERO;

    /** 记账后余额 */
    @Column(name = "balance_after", nullable = false, precision = 14, scale = 4)
    private BigDecimal balanceAfter = BigDecimal.ZERO;

    /** 关联对象类型：question / paper / assignment / import_batch / export_task */
    @Column(name = "related_type", length = 16)
    private String relatedType;

    @Column(name = "related_id")
    private Long relatedId;

    /** 幂等键：同一请求 ID 只记一条 */
    @Column(name = "request_id", length = 64)
    private String requestId;

    /** 操作人（充值 / 调整时记录） */
    @Column(name = "operator_id")
    private Long operatorId;

    @Column(name = "note", length = 255)
    private String note;

    @Column(name = "created_at", nullable = false)
    private LocalDateTime createdAt;

    @PrePersist
    public void onCreate() {
        if (createdAt == null) {
            createdAt = LocalDateTime.now();
        }
    }

    /** 消费流水（金额自动取负） */
    public static WalletLedger consume(
            Long walletId,
            String itemCode,
            BigDecimal quantity,
            BigDecimal unitPrice,
            BigDecimal balanceAfter,
            String requestId
    ) {
        WalletLedger ledger = new WalletLedger();
        ledger.walletId = walletId;
        ledger.entryType = EntryType.CONSUME;
        ledger.itemCode = itemCode;
        ledger.quantity = quantity;
        ledger.unitPrice = unitPrice;
        ledger.amount = unitPrice.multiply(quantity).negate();
        ledger.balanceAfter = balanceAfter;
        ledger.requestId = requestId;
        return ledger;
    }

    /** 充值流水 */
    public static WalletLedger recharge(Long walletId, BigDecimal amount, BigDecimal balanceAfter) {
        WalletLedger ledger = new WalletLedger();
        ledger.walletId = walletId;
        ledger.entryType = EntryType.RECHARGE;
        ledger.quantity = BigDecimal.ONE;
        ledger.unitPrice = amount;
        ledger.amount = amount;
        ledger.balanceAfter = balanceAfter;
        return ledger;
    }

    public Long getId() {
        return id;
    }

    public void setId(Long id) {
        this.id = id;
    }

    public Long getWalletId() {
        return walletId;
    }

    public void setWalletId(Long walletId) {
        this.walletId = walletId;
    }

    public EntryType getEntryType() {
        return entryType;
    }

    public void setEntryType(EntryType entryType) {
        this.entryType = entryType;
    }

    public String getItemCode() {
        return itemCode;
    }

    public void setItemCode(String itemCode) {
        this.itemCode = itemCode;
    }

    public BigDecimal getQuantity() {
        return quantity;
    }

    public void setQuantity(BigDecimal quantity) {
        this.quantity = quantity;
    }

    public BigDecimal getUnitPrice() {
        return unitPrice;
    }

    public void setUnitPrice(BigDecimal unitPrice) {
        this.unitPrice = unitPrice;
    }

    public BigDecimal getAmount() {
        return amount;
    }

    public void setAmount(BigDecimal amount) {
        this.amount = amount;
    }

    public BigDecimal getBalanceAfter() {
        return balanceAfter;
    }

    public void setBalanceAfter(BigDecimal balanceAfter) {
        this.balanceAfter = balanceAfter;
    }

    public String getRelatedType() {
        return relatedType;
    }

    public void setRelatedType(String relatedType) {
        this.relatedType = relatedType;
    }

    public Long getRelatedId() {
        return relatedId;
    }

    public void setRelatedId(Long relatedId) {
        this.relatedId = relatedId;
    }

    public String getRequestId() {
        return requestId;
    }

    public void setRequestId(String requestId) {
        this.requestId = requestId;
    }

    public Long getOperatorId() {
        return operatorId;
    }

    public void setOperatorId(Long operatorId) {
        this.operatorId = operatorId;
    }

    public String getNote() {
        return note;
    }

    public void setNote(String note) {
        this.note = note;
    }

    public LocalDateTime getCreatedAt() {
        return createdAt;
    }

    public void setCreatedAt(LocalDateTime createdAt) {
        this.createdAt = createdAt;
    }
}
