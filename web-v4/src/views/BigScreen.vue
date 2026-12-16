<template>
  <div class="screen-page">
    <RouterLink to="/" class="screen-back">← 返回总览</RouterLink>
    <iframe
      class="screen-frame"
      src="http://127.0.0.1:5181/"
      title="智慧农场 3D 数字孪生大屏"
      loading="eager"
      allowfullscreen
    ></iframe>
  </div>
</template>

<style scoped>
.screen-page {
  position: fixed;
  inset: 0;
  z-index: 2000;
  background: #02101a;
}
.screen-frame {
  width: 100vw;
  height: 100vh;
  border: 0;
  display: block;
}
.screen-back {
  position: fixed;
  left: 14px;
  bottom: 14px;
  z-index: 3000;
  padding: 7px 12px;
  border-radius: 10px;
  background: rgba(3, 44, 24, .86);
  border: 1px solid rgba(124, 255, 155, .55);
  color: #dfffe8;
  font-size: 12px;
  text-decoration: none;
  backdrop-filter: blur(6px);
}
.screen-back:hover { background: rgba(22, 163, 74, .95); color: #fff; }
</style>
