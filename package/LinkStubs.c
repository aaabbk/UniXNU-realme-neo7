// SPDX-License-Identifier: BSD-2-Clause-Patent
// Optional board hooks referenced by ArmCpu. This bring-up image installs no
// platform sleep/idle callback and no board display/power probe, so the weak
// imports resolve to zero and ArmCpu keeps its default WFI path.
volatile unsigned int native_legacy_panel_off = 0;
volatile unsigned int native_external_display_active = 0;
volatile unsigned int sheng_system_sleeping = 0;
void (*arm64_platform_sleep_hook)(int) = 0;
_Bool (*arm64_platform_idle_enter_hook)(unsigned int, int, _Bool (*)(void)) = 0;
void (*arm64_platform_idle_resume_hook)(unsigned int) = 0;

_Bool sheng_sched_has_active_gpu_render(void)
{
  return 0;
}
