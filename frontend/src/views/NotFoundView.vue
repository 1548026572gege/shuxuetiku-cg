<template>
  <div class="container page">
    <div class="not-found card">
      <p class="code">404</p>
      <h1 class="page-title">页面不存在</h1>
      <p class="muted">你访问的页面可能已移动，或链接有误。</p>
      <div class="row gap-8 actions">
        <RouterLink class="btn btn-primary" to="/">回到首页</RouterLink>
        <RouterLink class="btn" to="/questions">去题库检索</RouterLink>
      </div>
    </div>
  </div>
</template>

<style scoped>
.not-found {
  padding: 72px 24px;
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
}

.code {
  font-family: var(--font-serif);
  font-size: 64px;
  line-height: 1;
  color: var(--c-line-strong);
}

.actions {
  margin-top: 10px;
}
</style>
