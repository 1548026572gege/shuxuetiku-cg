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
import jakarta.persistence.PreUpdate;
import jakarta.persistence.Table;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.util.Locale;

/**
 * 余额账户（对应 backend/sql/wallet.sql 的 wallet 表）。
 *
 * <p>四个版本统一「预充值 + 按量扣费」：
 * <ul>
 *   <li>学生版 / 教师版 / 测试版：ownerType = USER，挂在个人账号；</li>
 *   <li>学校版：ownerType = SCHOOL，校级余额池，成员共享。</li>
 * </ul>
 *
 * <p>注意：DDL 中的两个部分唯一索引（一个用户 / 一所学校只保留一个账户）
 * 无法用 JPA 注解表达，需由数据库保证；user_id / school_id 也只做普通外键，
 * 这里保留 Long 以避免与用户、学校模块的实体强耦合。
 */
@Entity
@Table(
        name = "wallet",
        indexes = {
                @Index(name = "idx_wallet_plan_status", columnList = "plan_code,status")
        }
)
public class Wallet {

    /** 账户归属类型 */
    public enum OwnerType {
        /** 个人账号（学生版 / 教师版 / 测试版） */
        USER,
        /** 学校 / 机构（学校版，校级余额池） */
        SCHOOL
    }

    /** 版本：与 wallet.plan_code 的 student / teacher / school / test 对应 */
    public enum PlanCode {
        STUDENT,
        TEACHER,
        SCHOOL,
        TEST
    }

    /** 账户状态 */
    public enum Status {
        /** 正常可用 */
        ACTIVE,
        /** 冻结（欠费风控等） */
        FROZEN,
        /** 已注销 */
        CLOSED
    }

    /*
     * 数据库存小写（student / teacher / school / test、active …），
     * Java 枚举按规范用大写，这里用 AttributeConverter 做大小写转换。
     */

    @Converter
    public static class OwnerTypeConverter implements AttributeConverter<OwnerType, String> {
        @Override
        public String convertToDatabaseColumn(OwnerType attribute) {
            return attribute == null ? null : attribute.name().toLowerCase(Locale.ROOT);
        }

        @Override
        public OwnerType convertToEntityAttribute(String dbData) {
            return dbData == null ? null : OwnerType.valueOf(dbData.toUpperCase(Locale.ROOT));
        }
    }

    @Converter
    public static class PlanCodeConverter implements AttributeConverter<PlanCode, String> {
        @Override
        public String convertToDatabaseColumn(PlanCode attribute) {
            return attribute == null ? null : attribute.name().toLowerCase(Locale.ROOT);
        }

        @Override
        public PlanCode convertToEntityAttribute(String dbData) {
            return dbData == null ? null : PlanCode.valueOf(dbData.toUpperCase(Locale.ROOT));
        }
    }

    @Converter
    public static class StatusConverter implements AttributeConverter<Status, String> {
        @Override
        public String convertToDatabaseColumn(Status attribute) {
            return attribute == null ? null : attribute.name().toLowerCase(Locale.ROOT);
        }

        @Override
        public Status convertToEntityAttribute(String dbData) {
            return dbData == null ? null : Status.valueOf(dbData.toUpperCase(Locale.ROOT));
        }
    }

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Convert(converter = OwnerTypeConverter.class)
    @Column(name = "owner_type", nullable = false, length = 8)
    private OwnerType ownerType = OwnerType.USER;

    /** ownerType = USER 时有值 */
    @Column(name = "user_id")
    private Long userId;

    /** ownerType = SCHOOL 时有值 */
    @Column(name = "school_id")
    private Long schoolId;

    @Convert(converter = PlanCodeConverter.class)
    @Column(name = "plan_code", nullable = false, length = 16)
    private PlanCode planCode = PlanCode.STUDENT;

    /** 可用余额（元），与流水 amount 同精度 */
    @Column(name = "balance", nullable = false, precision = 14, scale = 4)
    private BigDecimal balance = BigDecimal.ZERO;

    /** 进行中请求的预冻结金额（元） */
    @Column(name = "frozen", nullable = false, precision = 14, scale = 4)
    private BigDecimal frozen = BigDecimal.ZERO;

    @Convert(converter = StatusConverter.class)
    @Column(name = "status", nullable = false, length = 16)
    private Status status = Status.ACTIVE;

    /** 测试版单日调用上限，NULL 表示不限制 */
    @Column(name = "daily_limit")
    private Integer dailyLimit;

    @Column(name = "daily_used", nullable = false)
    private Integer dailyUsed = 0;

    /** 当前限额统计日期，跨天时由业务层重置 dailyUsed */
    @Column(name = "daily_date")
    private LocalDate dailyDate;

    /** 余额提醒阈值：学生 5 元、教师 20 元、学校 200 元 */
    @Column(name = "low_balance_threshold", nullable = false, precision = 10, scale = 2)
    private BigDecimal lowBalanceThreshold = new BigDecimal("5.00");

    @Column(name = "created_at", nullable = false)
    private LocalDateTime createdAt;

    @Column(name = "updated_at", nullable = false)
    private LocalDateTime updatedAt;

    @PrePersist
    public void onCreate() {
        LocalDateTime now = LocalDateTime.now();
        if (createdAt == null) {
            createdAt = now;
        }
        updatedAt = now;
    }

    @PreUpdate
    public void onUpdate() {
        updatedAt = LocalDateTime.now();
    }

    /** 是否测试版（单价 1 折、不可充值、有日限额） */
    public boolean isTestPlan() {
        return planCode == PlanCode.TEST;
    }

    /** 余额是否已低于提醒阈值 */
    public boolean isLowBalance() {
        return balance.compareTo(lowBalanceThreshold) <= 0;
    }

    public Long getId() {
        return id;
    }

    public void setId(Long id) {
        this.id = id;
    }

    public OwnerType getOwnerType() {
        return ownerType;
    }

    public void setOwnerType(OwnerType ownerType) {
        this.ownerType = ownerType;
    }

    public Long getUserId() {
        return userId;
    }

    public void setUserId(Long userId) {
        this.userId = userId;
    }

    public Long getSchoolId() {
        return schoolId;
    }

    public void setSchoolId(Long schoolId) {
        this.schoolId = schoolId;
    }

    public PlanCode getPlanCode() {
        return planCode;
    }

    public void setPlanCode(PlanCode planCode) {
        this.planCode = planCode;
    }

    public BigDecimal getBalance() {
        return balance;
    }

    public void setBalance(BigDecimal balance) {
        this.balance = balance;
    }

    public BigDecimal getFrozen() {
        return frozen;
    }

    public void setFrozen(BigDecimal frozen) {
        this.frozen = frozen;
    }

    public Status getStatus() {
        return status;
    }

    public void setStatus(Status status) {
        this.status = status;
    }

    public Integer getDailyLimit() {
        return dailyLimit;
    }

    public void setDailyLimit(Integer dailyLimit) {
        this.dailyLimit = dailyLimit;
    }

    public Integer getDailyUsed() {
        return dailyUsed;
    }

    public void setDailyUsed(Integer dailyUsed) {
        this.dailyUsed = dailyUsed;
    }

    public LocalDate getDailyDate() {
        return dailyDate;
    }

    public void setDailyDate(LocalDate dailyDate) {
        this.dailyDate = dailyDate;
    }

    public BigDecimal getLowBalanceThreshold() {
        return lowBalanceThreshold;
    }

    public void setLowBalanceThreshold(BigDecimal lowBalanceThreshold) {
        this.lowBalanceThreshold = lowBalanceThreshold;
    }

    public LocalDateTime getCreatedAt() {
        return createdAt;
    }

    public void setCreatedAt(LocalDateTime createdAt) {
        this.createdAt = createdAt;
    }

    public LocalDateTime getUpdatedAt() {
        return updatedAt;
    }

    public void setUpdatedAt(LocalDateTime updatedAt) {
        this.updatedAt = updatedAt;
    }
}
