package com.shuxuetiku.billing.repository;

import com.shuxuetiku.billing.entity.WalletLedger;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import org.springframework.stereotype.Repository;

import java.math.BigDecimal;
import java.time.LocalDateTime;
import java.util.Collection;
import java.util.List;
import java.util.Optional;

/**
 * 扣费 / 充值流水仓储。
 *
 * <p>月度对账：按账户（或学校下多个账户）+ 时间段汇总 consumption / recharge，
 * 明细可按计费项聚合，用于第六章「每月 1 日生成上月账单」。
 */
@Repository
public interface WalletLedgerRepository extends JpaRepository<WalletLedger, Long> {

    /** 幂等查询：同一请求 ID 是否已经扣过费 */
    Optional<WalletLedger> findByWalletIdAndRequestId(Long walletId, String requestId);

    boolean existsByWalletIdAndRequestId(Long walletId, String requestId);

    /** 账户流水明细（分页，最新在前） */
    Page<WalletLedger> findByWalletIdOrderByCreatedAtDesc(Long walletId, Pageable pageable);

    /** 按时间段查明细（左闭右开：[start, end)） */
    Page<WalletLedger> findByWalletIdAndCreatedAtGreaterThanEqualAndCreatedAtLessThanOrderByCreatedAtDesc(
            Long walletId,
            LocalDateTime start,
            LocalDateTime end,
            Pageable pageable
    );

    /** 按计费项查明细 */
    Page<WalletLedger> findByWalletIdAndItemCodeOrderByCreatedAtDesc(
            Long walletId,
            String itemCode,
            Pageable pageable
    );

    /** 按关联对象反查流水（题目 / 试卷 / 作业 / 导入批次） */
    List<WalletLedger> findByRelatedTypeAndRelatedId(String relatedType, Long relatedId);

    /** 明细检索：时间段 + 可选计费项，按时间倒序 */
    @Query("""
            select l
              from WalletLedger l
             where l.walletId = :walletId
               and l.createdAt >= :start
               and l.createdAt < :end
               and (:itemCode is null or l.itemCode = :itemCode)
             order by l.createdAt desc
            """)
    Page<WalletLedger> search(
            @Param("walletId") Long walletId,
            @Param("itemCode") String itemCode,
            @Param("start") LocalDateTime start,
            @Param("end") LocalDateTime end,
            Pageable pageable
    );

    /** 单账户某类流水在时间段内的金额合计（消费为负，充值/退回为正） */
    @Query("""
            select coalesce(sum(l.amount), 0)
              from WalletLedger l
             where l.walletId = :walletId
               and l.entryType = :entryType
               and l.createdAt >= :start
               and l.createdAt < :end
            """)
    BigDecimal sumAmount(
            @Param("walletId") Long walletId,
            @Param("entryType") WalletLedger.EntryType entryType,
            @Param("start") LocalDateTime start,
            @Param("end") LocalDateTime end
    );

    /** 学校版账单：多个成员账户合并汇总 */
    @Query("""
            select coalesce(sum(l.amount), 0)
              from WalletLedger l
             where l.walletId in :walletIds
               and l.entryType = :entryType
               and l.createdAt >= :start
               and l.createdAt < :end
            """)
    BigDecimal sumAmountByWallets(
            @Param("walletIds") Collection<Long> walletIds,
            @Param("entryType") WalletLedger.EntryType entryType,
            @Param("start") LocalDateTime start,
            @Param("end") LocalDateTime end
    );

    /** 按计费项汇总（账单分组行） */
    @Query("""
            select l.itemCode as itemCode,
                   count(l) as times,
                   coalesce(sum(l.quantity), 0) as quantity,
                   coalesce(sum(l.amount), 0) as amount
              from WalletLedger l
             where l.walletId = :walletId
               and l.entryType = :entryType
               and l.createdAt >= :start
               and l.createdAt < :end
             group by l.itemCode
             order by l.itemCode
            """)
    List<ItemSummary> summarizeByItem(
            @Param("walletId") Long walletId,
            @Param("entryType") WalletLedger.EntryType entryType,
            @Param("start") LocalDateTime start,
            @Param("end") LocalDateTime end
    );

    /** 某时间段内的流水条数（对账页脚 / 导出校验） */
    long countByWalletIdAndCreatedAtGreaterThanEqualAndCreatedAtLessThan(
            Long walletId,
            LocalDateTime start,
            LocalDateTime end
    );

    /** 账单分组行投影 */
    interface ItemSummary {
        /** 计费项：ai_analysis / ai_grade / export_pdf … */
        String getItemCode();

        /** 调用次数 */
        Long getTimes();

        /** 数量合计（份 / 题 / GB·月） */
        BigDecimal getQuantity();

        /** 金额合计（消费为负） */
        BigDecimal getAmount();
    }
}
