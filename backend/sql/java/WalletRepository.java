package com.shuxuetiku.billing.repository;

import com.shuxuetiku.billing.entity.Wallet;
import jakarta.persistence.LockModeType;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import org.springframework.stereotype.Repository;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.List;
import java.util.Optional;

/**
 * 余额账户仓储。
 *
 * <p>扣费/充值都走带条件的原子 UPDATE，避免「先查后改」的并发超扣；
 * 需要行锁时用 {@link #findByIdForUpdate(Long)}（调用方需在事务内）。
 */
@Repository
public interface WalletRepository extends JpaRepository<Wallet, Long> {

    /** 个人账户：一个用户只有一个（对应 wallet 的部分唯一索引） */
    Optional<Wallet> findByUserId(Long userId);

    /** 学校账户：一所学校只有一个 */
    Optional<Wallet> findBySchoolId(Long schoolId);

    List<Wallet> findByPlanCode(Wallet.PlanCode planCode);

    long countByPlanCode(Wallet.PlanCode planCode);

    /** 行锁读取，用于「冻结 → 扣费」这类需要串行的流程（必须在事务内调用） */
    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select w from Wallet w where w.id = :id")
    Optional<Wallet> findByIdForUpdate(@Param("id") Long id);

    /**
     * 原子扣费：余额足够才扣，返回受影响行数（0 表示余额不足或账户不可用）。
     * 调用方需自行写 wallet_ledger 流水。
     */
    @Modifying(clearAutomatically = true, flushAutomatically = true)
    @Query("""
            update Wallet w
               set w.balance = w.balance - :amount,
                   w.updatedAt = current_timestamp
             where w.id = :id
               and w.status = com.shuxuetiku.billing.entity.Wallet.Status.ACTIVE
               and w.balance >= :amount
            """)
    int deduct(@Param("id") Long id, @Param("amount") BigDecimal amount);

    /** 原子入账：充值 / 退回 / 人工调增 */
    @Modifying(clearAutomatically = true, flushAutomatically = true)
    @Query("""
            update Wallet w
               set w.balance = w.balance + :amount,
                   w.updatedAt = current_timestamp
             where w.id = :id
            """)
    int credit(@Param("id") Long id, @Param("amount") BigDecimal amount);

    /** 预冻结：请求开始先占额度，成功转扣费、失败释放 */
    @Modifying(clearAutomatically = true, flushAutomatically = true)
    @Query("""
            update Wallet w
               set w.frozen = w.frozen + :amount,
                   w.updatedAt = current_timestamp
             where w.id = :id
               and w.balance - w.frozen >= :amount
            """)
    int freeze(@Param("id") Long id, @Param("amount") BigDecimal amount);

    /** 释放冻结（不扣款） */
    @Modifying(clearAutomatically = true, flushAutomatically = true)
    @Query("""
            update Wallet w
               set w.frozen = case when w.frozen >= :amount then w.frozen - :amount else 0 end,
                   w.updatedAt = current_timestamp
             where w.id = :id
            """)
    int release(@Param("id") Long id, @Param("amount") BigDecimal amount);

    /** 冻结转扣费：扣余额、减冻结 */
    @Modifying(clearAutomatically = true, flushAutomatically = true)
    @Query("""
            update Wallet w
               set w.balance = w.balance - :amount,
                   w.frozen = case when w.frozen >= :amount then w.frozen - :amount else 0 end,
                   w.updatedAt = current_timestamp
             where w.id = :id
               and w.balance >= :amount
            """)
    int settleFrozen(@Param("id") Long id, @Param("amount") BigDecimal amount);

    /** 余额低于各自提醒阈值的账户，用于发送提醒 */
    @Query("select w from Wallet w where w.status = com.shuxuetiku.billing.entity.Wallet.Status.ACTIVE "
            + "and w.balance <= w.lowBalanceThreshold")
    List<Wallet> findLowBalanceWallets();

    /** 测试版跨天重置日计数（由定时任务或首次调用时触发） */
    @Modifying(clearAutomatically = true, flushAutomatically = true)
    @Query("""
            update Wallet w
               set w.dailyUsed = 0,
                   w.dailyDate = :date,
                   w.updatedAt = current_timestamp
             where w.id = :id
               and (w.dailyDate is null or w.dailyDate <> :date)
            """)
    int resetDailyUsage(@Param("id") Long id, @Param("date") LocalDate date);

    /** 测试版计数 +1，返回 1 表示未超日限额 */
    @Modifying(clearAutomatically = true, flushAutomatically = true)
    @Query("""
            update Wallet w
               set w.dailyUsed = w.dailyUsed + 1,
                   w.updatedAt = current_timestamp
             where w.id = :id
               and (w.dailyLimit is null or w.dailyUsed < w.dailyLimit)
            """)
    int increaseDailyUsage(@Param("id") Long id);
}
