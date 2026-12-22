/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file           : main.c
  * @brief          : Main program body
  ******************************************************************************
  * @attention
  *
  * Copyright (c) 2026 STMicroelectronics.
  * All rights reserved.
  *
  * This software is licensed under terms that can be found in the LICENSE file
  * in the root directory of this software component.
  * If no LICENSE file comes with this software, it is provided AS-IS.
  *
  ******************************************************************************
  */
/* USER CODE END Header */
/* Includes ------------------------------------------------------------------*/
#include "main.h"
#include "usb_device.h"

/* Private includes ----------------------------------------------------------*/
/* USER CODE BEGIN Includes */
#include <stdio.h>
#include <string.h>
#include <ctype.h>
#include "usbd_cdc_if.h"
/* USER CODE END Includes */

/* Private typedef -----------------------------------------------------------*/
/* USER CODE BEGIN PTD */

/* USER CODE END PTD */

/* Private define ------------------------------------------------------------*/
/* USER CODE BEGIN PD */

/* USER CODE END PD */

/* Private macro -------------------------------------------------------------*/
/* USER CODE BEGIN PM */

/* USER CODE END PM */

/* Private variables ---------------------------------------------------------*/
ADC_HandleTypeDef hadc1;
DMA_HandleTypeDef hdma_adc1;

TIM_HandleTypeDef htim2;

/* USER CODE BEGIN PV */
#define N_SAMPLES        2048U
#define CAL_FLASH_ADDR   0x08020000U      // STM32F401RCT6 Sector 5 (128 KB)
#define CAL_FLASH_SECTOR FLASH_SECTOR_5
#define CAL_MAGIC        0x504C4D31U      // "PLM1"
#define CAL_VERSION      1U

typedef struct {
  uint32_t magic;
  uint32_t version;
  float vref_mv;
  float vcap_div;
  float r_chg_ohm;
  float r_shunt_ohm;
  float gain_sp;
  float off_sp_mv;
  float gain_sm;
  float off_sm_mv;
  float zero_diff_mv;
  float c_bank_uf;
  float r_loop_extra_ohm;
  uint32_t checksum;
} CalData_t;

typedef struct {
  uint32_t i_peak_ma;
  int32_t  t_peak_us;
  uint8_t  clipped_or_tripped;
} ShotStats_t;

static CalData_t cal;
static uint16_t dma_buf[N_SAMPLES];
static volatile uint8_t dma_done = 0;
static uint8_t adc_42mhz = 1;             // 1 = 42 MHz overclock (2.80 MSPS), 0 = 21 MHz stock

static char rx_buf[96];
static volatile uint16_t rx_idx = 0;
static volatile uint8_t rx_ready = 0;

static uint8_t hold_mode = 0;
static uint32_t hold_start_ms = 0;
static uint32_t hold_last_print = 0;

static uint8_t s1_valid = 0;
static float s1_sp_mv = 0.0f, s1_sm_mv = 0.0f, s1_true_mv = 0.0f;
static float last_vrail_v = 11.7f;
/* USER CODE END PV */

/* Private function prototypes -----------------------------------------------*/
void SystemClock_Config(void);
static void MX_GPIO_Init(void);
static void MX_DMA_Init(void);
static void MX_ADC1_Init(void);
static void MX_TIM2_Init(void);
/* USER CODE BEGIN PFP */
void usb_rx_callback(uint8_t *buf, uint32_t len);
static void usb_send_str(const char *s);
static void fmt_f(char *out, size_t sz, float v, int dec);
static float parse_float(const char *s, const char **next);
static uint32_t cal_checksum(const CalData_t *c);
static void cal_load_defaults(void);
static void cal_load_flash(void);
static uint8_t cal_save_flash(void);
static void adc_set_clock_mode(uint8_t enable_42mhz);
static void lin_force_low(void);
static void lin_force_high(void);
static void lin_arm_one_pulse(uint32_t pre_us, uint32_t pulse_us);
static uint16_t adc_read_single(uint32_t channel);
static float adc_to_mv(uint16_t raw);
static float read_vcap_v(void);
static void charge_set(uint8_t on);
static void discharge_set(uint8_t on);
static void all_off(void);
static void set_vcap_mv(int32_t target_mv, uint32_t timeout_ms);
static void measure_dcr_raw(float *sp_mv, float *sm_mv, float *vc_v, float *sh_mv, uint32_t *n_out, uint8_t *sd_out);
static void send_cal_line(void);
static void send_info(void);
static ShotStats_t run_pulse_test(int id, int32_t target_mv, uint32_t pre_us,
                                  uint32_t pulse_us, uint32_t sample_time,
                                  uint32_t dt_ns, uint8_t stream);
static void run_inductor_test(uint8_t n_warmup, uint8_t n_shots);
static void handle_command(char *cmd);
/* USER CODE END PFP */

/* Private user code ---------------------------------------------------------*/
/* USER CODE BEGIN 0 */
void HAL_ADC_ConvCpltCallback(ADC_HandleTypeDef *hadc)
{
  if (hadc->Instance == ADC1) dma_done = 1;
}

void usb_rx_callback(uint8_t *buf, uint32_t len)
{
  if (rx_ready) return;
  for (uint32_t i = 0; i < len; i++)
  {
    char c = (char)buf[i];
    if (c == '\r' || c == '\n')
    {
      if (rx_idx > 0)
      {
        rx_buf[rx_idx] = '\0';
        rx_ready = 1;
        return;
      }
    }
    else if (rx_idx < (sizeof(rx_buf) - 1))
    {
      rx_buf[rx_idx++] = c;
    }
  }
}

static void usb_send_str(const char *s)
{
  uint16_t len = (uint16_t)strlen(s);
  uint32_t t0 = HAL_GetTick();
  while (CDC_Transmit_FS((uint8_t *)s, len) == USBD_BUSY)
  {
    if ((HAL_GetTick() - t0) > 100) break;
  }
}

static void fmt_f(char *out, size_t sz, float v, int dec)
{
  int32_t mult = (dec == 1) ? 10 : (dec == 2) ? 100 : (dec == 4) ? 10000 : 1000;
  int neg = (v < 0.0f);
  if (neg) v = -v;
  int32_t scaled = (int32_t)(v * (float)mult + 0.5f);
  int32_t whole = scaled / mult;
  int32_t frac  = scaled % mult;
  if (dec == 1)      snprintf(out, sz, "%s%ld.%01ld", neg ? "-" : "", (long)whole, (long)frac);
  else if (dec == 2) snprintf(out, sz, "%s%ld.%02ld", neg ? "-" : "", (long)whole, (long)frac);
  else if (dec == 4) snprintf(out, sz, "%s%ld.%04ld", neg ? "-" : "", (long)whole, (long)frac);
  else               snprintf(out, sz, "%s%ld.%03ld", neg ? "-" : "", (long)whole, (long)frac);
}

static float parse_float(const char *s, const char **next)
{
  while (*s == ' ' || *s == '\t' || *s == ',') s++;
  float sign = 1.0f;
  if (*s == '-') { sign = -1.0f; s++; }
  else if (*s == '+') { s++; }

  float val = 0.0f;
  while (*s >= '0' && *s <= '9') { val = val * 10.0f + (float)(*s - '0'); s++; }
  if (*s == '.')
  {
    s++;
    float frac = 0.1f;
    while (*s >= '0' && *s <= '9') { val += (float)(*s - '0') * frac; frac *= 0.1f; s++; }
  }
  if (next) *next = s;
  return sign * val;
}

static uint32_t cal_checksum(const CalData_t *c)
{
  const uint32_t *w = (const uint32_t *)c;
  uint32_t n = (sizeof(CalData_t) / 4U) - 1U;
  uint32_t sum = 0xA5A55A5AU;
  for (uint32_t i = 0; i < n; i++) sum = (sum * 33U) ^ w[i];
  return sum;
}

static void cal_load_defaults(void)
{
  cal.magic            = CAL_MAGIC;
  cal.version          = CAL_VERSION;
  cal.vref_mv          = 3300.0f;
  cal.vcap_div         = 5.90f;
  cal.r_chg_ohm        = 55.0f;
  cal.r_shunt_ohm      = 0.1111f;
  cal.gain_sp          = 21.0f;
  cal.off_sp_mv        = 0.0f;
  cal.gain_sm          = 21.0f;
  cal.off_sm_mv        = 0.0f;
  cal.zero_diff_mv     = 0.0f;
  cal.c_bank_uf        = 4000.0f;
  cal.r_loop_extra_ohm = 0.045f;
  cal.checksum         = cal_checksum(&cal);
}

static void cal_load_flash(void)
{
  const CalData_t *stored = (const CalData_t *)CAL_FLASH_ADDR;
  if (stored->magic == CAL_MAGIC && stored->version == CAL_VERSION &&
      stored->checksum == cal_checksum(stored))
  {
    memcpy(&cal, stored, sizeof(CalData_t));
  }
  else
  {
    cal_load_defaults();
  }
}

static uint8_t cal_save_flash(void)
{
  cal.magic    = CAL_MAGIC;
  cal.version  = CAL_VERSION;
  cal.checksum = cal_checksum(&cal);

  HAL_FLASH_Unlock();
  FLASH_EraseInitTypeDef erase = {0};
  uint32_t sector_err = 0;
  erase.TypeErase    = FLASH_TYPEERASE_SECTORS;
  erase.VoltageRange = FLASH_VOLTAGE_RANGE_3;
  erase.Sector       = CAL_FLASH_SECTOR;
  erase.NbSectors    = 1;

  if (HAL_FLASHEx_Erase(&erase, &sector_err) != HAL_OK)
  {
    HAL_FLASH_Lock();
    return 0;
  }

  const uint32_t *w = (const uint32_t *)&cal;
  uint32_t n = sizeof(CalData_t) / 4U;
  for (uint32_t i = 0; i < n; i++)
  {
    if (HAL_FLASH_Program(FLASH_TYPEPROGRAM_WORD, CAL_FLASH_ADDR + i * 4U, w[i]) != HAL_OK)
    {
      HAL_FLASH_Lock();
      return 0;
    }
  }
  HAL_FLASH_Lock();
  return 1;
}

// Switch ADC prescaler cleanly between PCLK2/2 (42 MHz) and PCLK2/4 (21 MHz)
static void adc_set_clock_mode(uint8_t enable_42mhz)
{
  adc_42mhz = enable_42mhz ? 1U : 0U;
  HAL_ADC_Stop(&hadc1);
  hadc1.Init.ClockPrescaler = adc_42mhz ? ADC_CLOCK_SYNC_PCLK_DIV2 : ADC_CLOCK_SYNC_PCLK_DIV4;
  HAL_ADC_Init(&hadc1);
}

static void charge_set(uint8_t on)
{
  if (on) HAL_GPIO_WritePin(GPIOB, GPIO_PIN_8, GPIO_PIN_RESET);
  HAL_GPIO_WritePin(GPIOB, GPIO_PIN_7, on ? GPIO_PIN_SET : GPIO_PIN_RESET);
}

static void discharge_set(uint8_t on)
{
  if (on) HAL_GPIO_WritePin(GPIOB, GPIO_PIN_7, GPIO_PIN_RESET);
  HAL_GPIO_WritePin(GPIOB, GPIO_PIN_8, on ? GPIO_PIN_SET : GPIO_PIN_RESET);
}

static void lin_force_low(void)
{
  TIM2->CR1 &= ~(TIM_CR1_CEN | TIM_CR1_OPM);
  TIM2->CCMR2 = (TIM2->CCMR2 & ~TIM_CCMR2_OC3M_Msk) | (4U << TIM_CCMR2_OC3M_Pos);
  TIM2->CCER |= TIM_CCER_CC3E;
  TIM2->EGR = TIM_EGR_UG;
}

static void lin_force_high(void)
{
  lin_force_low();
  HAL_Delay(1);
  TIM2->CCMR2 = (TIM2->CCMR2 & ~TIM_CCMR2_OC3M_Msk) | (5U << TIM_CCMR2_OC3M_Pos);
  TIM2->CCER |= TIM_CCER_CC3E;
  TIM2->EGR = TIM_EGR_UG;
}

static void all_off(void)
{
  charge_set(0);
  discharge_set(0);
  lin_force_low();
  hold_mode = 0;
  HAL_GPIO_WritePin(GPIOC, GPIO_PIN_13, GPIO_PIN_SET);
}

static void lin_arm_one_pulse(uint32_t pre_us, uint32_t pulse_us)
{
  lin_force_low();
  TIM2->PSC  = 83U;                // 84 MHz / 84 = 1 us/tick
  TIM2->CCR3 = pre_us;
  TIM2->ARR  = pre_us + pulse_us;
  TIM2->CNT  = 0U;
  TIM2->EGR  = TIM_EGR_UG;
  TIM2->SR   = 0U;
  TIM2->CR1 |= TIM_CR1_OPM;
  TIM2->CCMR2 = (TIM2->CCMR2 & ~TIM_CCMR2_OC3M_Msk) | (7U << TIM_CCMR2_OC3M_Pos);
  TIM2->CCER |= TIM_CCER_CC3E;
}

// 480-cycle sampling (~11.4 us @ 42 MHz) + dummy discard for clean high-Z DCR/Vcap reads
static uint16_t adc_read_single(uint32_t channel)
{
  hadc1.Instance->CR2 &= ~(ADC_CR2_CONT | ADC_CR2_DMA);
  ADC_ChannelConfTypeDef sConfig = {0};
  sConfig.Channel      = channel;
  sConfig.Rank         = 1;
  sConfig.SamplingTime = ADC_SAMPLETIME_480CYCLES;
  HAL_ADC_ConfigChannel(&hadc1, &sConfig);

  HAL_ADC_Start(&hadc1);
  HAL_ADC_PollForConversion(&hadc1, 10);
  (void)HAL_ADC_GetValue(&hadc1);
  HAL_ADC_Stop(&hadc1);

  HAL_ADC_Start(&hadc1);
  HAL_ADC_PollForConversion(&hadc1, 10);
  uint16_t val = (uint16_t)HAL_ADC_GetValue(&hadc1);
  HAL_ADC_Stop(&hadc1);
  return val;
}

static float adc_to_mv(uint16_t raw)
{
  return ((float)raw) * (cal.vref_mv / 4095.0f);
}

static float read_vcap_v(void)
{
  uint32_t sum = 0;
  for (int i = 0; i < 8; i++) sum += adc_read_single(ADC_CHANNEL_3);
  return (((float)sum / 8.0f) * (cal.vref_mv / 4095.0f) * cal.vcap_div) / 1000.0f;
}

static void set_vcap_mv(int32_t target_mv, uint32_t timeout_ms)
{
  uint32_t t0 = HAL_GetTick();
  while ((HAL_GetTick() - t0) < timeout_ms)
  {
    int32_t v = (int32_t)(read_vcap_v() * 1000.0f + 0.5f);
    if (v < target_mv - 60)      charge_set(1);
    else if (v > target_mv + 60) discharge_set(1);
    else                         break;
    HAL_Delay(2);
  }
  charge_set(0);
  discharge_set(0);
  HAL_Delay(15);
}

static void measure_dcr_raw(float *sp_mv, float *sm_mv, float *vc_v, float *sh_mv, uint32_t *n_out, uint8_t *sd_out)
{
  uint32_t sum_sp = 0, sum_sm = 0, sum_vc = 0, sum_sh = 0, n = 0;
  uint32_t t0 = HAL_GetTick();
  while ((HAL_GetTick() - t0) < 20)
  {
    sum_sp += adc_read_single(ADC_CHANNEL_1);
    sum_sm += adc_read_single(ADC_CHANNEL_2);
    sum_vc += adc_read_single(ADC_CHANNEL_3);
    sum_sh += adc_read_single(ADC_CHANNEL_4);
    n++;
  }
  if (n == 0) n = 1;
  float k = cal.vref_mv / 4095.0f;
  *sp_mv  = ((float)sum_sp / n) * k;
  *sm_mv  = ((float)sum_sm / n) * k;
  *vc_v   = (((float)sum_vc / n) * k * cal.vcap_div) / 1000.0f;
  *sh_mv  = ((float)sum_sh / n) * k;
  *n_out  = n;
  *sd_out = (uint8_t)HAL_GPIO_ReadPin(GPIOB, GPIO_PIN_9);
}

static void send_cal_line(void)
{
  char s[11][16], line[220];
  fmt_f(s[0], 16, cal.vref_mv, 1);
  fmt_f(s[1], 16, cal.vcap_div, 4);
  fmt_f(s[2], 16, cal.r_chg_ohm, 3);
  fmt_f(s[3], 16, cal.r_shunt_ohm, 4);
  fmt_f(s[4], 16, cal.gain_sp, 3);
  fmt_f(s[5], 16, cal.off_sp_mv, 3);
  fmt_f(s[6], 16, cal.gain_sm, 3);
  fmt_f(s[7], 16, cal.off_sm_mv, 3);
  fmt_f(s[8], 16, cal.zero_diff_mv, 3);
  fmt_f(s[9], 16, cal.c_bank_uf, 1);
  fmt_f(s[10], 16, cal.r_loop_extra_ohm, 4);

  snprintf(line, sizeof(line),
           "CAL,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s\r\n",
           s[0], s[1], s[2], s[3], s[4], s[5], s[6], s[7], s[8], s[9], s[10]);
  usb_send_str(line);
}

static void send_info(void)
{
  char a[16], b[16], c[16], d[16], line[180];
  send_cal_line();
  fmt_f(a, 16, read_vcap_v(), 3);
  fmt_f(b, 16, adc_to_mv(adc_read_single(ADC_CHANNEL_1)), 1);
  fmt_f(c, 16, adc_to_mv(adc_read_single(ADC_CHANNEL_2)), 1);
  fmt_f(d, 16, adc_to_mv(adc_read_single(ADC_CHANNEL_4)), 1);
  snprintf(line, sizeof(line), "LIVE,Vcap=%sV,Sp=%smV,Sm=%smV,Sh=%smV,SD=%u,Hold=%u,ADC=%uMHz\r\n",
           a, b, c, d, (unsigned)HAL_GPIO_ReadPin(GPIOB, GPIO_PIN_9),
           (unsigned)hold_mode, adc_42mhz ? 42U : 21U);
  usb_send_str(line);
}

static ShotStats_t run_pulse_test(int id, int32_t target_mv, uint32_t pre_us,
                                  uint32_t pulse_us, uint32_t sample_time,
                                  uint32_t dt_ns, uint8_t stream)
{
  char line[140];
  ShotStats_t st = {0, 0, 0};

  set_vcap_mv(target_mv, 2000);
  int32_t v_before = (int32_t)(read_vcap_v() * 1000.0f + 0.5f);
  uint8_t sd_before = (uint8_t)HAL_GPIO_ReadPin(GPIOB, GPIO_PIN_9);

  ADC_ChannelConfTypeDef sConfig = {0};
  sConfig.Channel      = ADC_CHANNEL_4; // PA4 = ADC_shunt
  sConfig.Rank         = 1;
  sConfig.SamplingTime = sample_time;
  HAL_ADC_ConfigChannel(&hadc1, &sConfig);

  lin_arm_one_pulse(pre_us, pulse_us);

  dma_done = 0;
  HAL_SuspendTick();
  hadc1.Instance->CR2 |= ADC_CR2_CONT;
  HAL_ADC_Start_DMA(&hadc1, (uint32_t *)dma_buf, N_SAMPLES);
  TIM2->CR1 |= TIM_CR1_CEN;

  uint32_t guard = 5000000U;
  while (!dma_done && --guard) {}
  guard = 5000000U;
  while ((TIM2->CR1 & TIM_CR1_CEN) && --guard) {}

  lin_force_low();
  HAL_ADC_Stop_DMA(&hadc1);
  hadc1.Instance->CR2 &= ~(ADC_CR2_CONT | ADC_CR2_DMA);
  HAL_ResumeTick();

  uint8_t sd_after = (uint8_t)HAL_GPIO_ReadPin(GPIOB, GPIO_PIN_9);
  HAL_Delay(2);
  int32_t v_after = (int32_t)(read_vcap_v() * 1000.0f + 0.5f);

  uint32_t base_sum = 0;
  for (uint16_t i = 0; i < 16; i++) base_sum += dma_buf[i];
  uint16_t base_adc = (uint16_t)(base_sum / 16U);

  uint16_t max_adc = 0, max_idx = 0;
  for (uint16_t i = 0; i < N_SAMPLES; i++)
  {
    if (dma_buf[i] > max_adc) { max_adc = dma_buf[i]; max_idx = i; }
  }
  float diff_mv = ((float)((max_adc > base_adc) ? (max_adc - base_adc) : 0)) * (cal.vref_mv / 4095.0f);
  st.i_peak_ma = (uint32_t)(diff_mv / cal.r_shunt_ohm);
  st.t_peak_us = (int32_t)(((uint32_t)max_idx * dt_ns) / 1000UL) - (int32_t)pre_us;
  st.clipped_or_tripped = (st.i_peak_ma >= 15000U || sd_after) ? 1U : 0U;

  if (stream)
  {
    snprintf(line, sizeof(line),
             "PULSE_HDR,%d,%ld,%ld,%lu,%lu,%lu,%u,%u,%u\r\n",
             id, (long)v_before, (long)v_after,
             (unsigned long)pre_us, (unsigned long)pulse_us,
             (unsigned long)dt_ns, sd_before, sd_after, N_SAMPLES);
    usb_send_str(line);

    for (uint16_t i = 0; i < N_SAMPLES; i += 16)
    {
      int pos = snprintf(line, sizeof(line), "P%d", id);
      for (uint16_t j = 0; j < 16 && (i + j) < N_SAMPLES; j++)
      {
        pos += snprintf(line + pos, sizeof(line) - pos, ",%u", dma_buf[i + j]);
      }
      snprintf(line + pos, sizeof(line) - pos, "\r\n");
      usb_send_str(line);
    }
  }

  HAL_Delay(60); // Let inductor current decay fully through FR207
  return st;
}

static void run_inductor_test(uint8_t n_warmup, uint8_t n_shots)
{
  char line[140], fv[16];
  uint32_t clk_mhz = adc_42mhz ? 42U : 21U;

  if (n_warmup > 5U) n_warmup = 5U;
  if (n_shots < 1U)  n_shots = 1U;
  if (n_shots > 10U) n_shots = 10U;

  all_off();
  HAL_GPIO_WritePin(GPIOC, GPIO_PIN_13, GPIO_PIN_RESET);
  usb_send_str("=== START ===\r\n");
  send_cal_line();
  snprintf(line, sizeof(line), "ADCCLK,%lu\r\n", (unsigned long)clk_mhz);
  usb_send_str(line);

  // --- STAGE 1: Charge Full & Verify 12V Supply ---
  charge_set(1);
  HAL_Delay(300); // Live 12V charges bank to ~8.7V in 300ms
  float v_check = read_vcap_v();
  if (v_check < 3.0f)
  {
    all_off();
    fmt_f(fv, sizeof(fv), v_check, 2);
    snprintf(line, sizeof(line), "ERR,NO_12V_SUPPLY (Vcap=%sV after 300ms, SD=%u)\r\n",
             fv, (unsigned)HAL_GPIO_ReadPin(GPIOB, GPIO_PIN_9));
    usb_send_str(line);
    return;
  }

  HAL_Delay(1000);
  charge_set(0);
  HAL_Delay(10);
  last_vrail_v = read_vcap_v();
  if (last_vrail_v < 4.5f)
  {
    all_off();
    fmt_f(fv, sizeof(fv), last_vrail_v, 2);
    snprintf(line, sizeof(line), "ERR,NO_12V_SUPPLY (Vrail=%sV)\r\n", fv);
    usb_send_str(line);
    return;
  }

  int32_t v_rail_mv = (int32_t)(last_vrail_v * 1000.0f + 0.5f);
  int32_t v_high_mv = v_rail_mv - 200;
  if (v_high_mv < 5000) v_high_mv = 5000;

  snprintf(line, sizeof(line), "RAIL,%ld\r\n", (long)v_rail_mv);
  usb_send_str(line);

  // --- STAGE 2: Silent Auto-Range + Contact-Cleaning Probe (40 us) ---
  uint32_t dt_fast = (15U * 1000U + clk_mhz / 2U) / clk_mhz;
  ShotStats_t probe = run_pulse_test(0, v_high_mv, 20, 40, ADC_SAMPLETIME_3CYCLES, dt_fast, 0);

  int32_t  shot_mv = v_high_mv;
  uint32_t shot_us = 120U;
  uint32_t smp     = ADC_SAMPLETIME_3CYCLES;
  uint32_t cyc     = 3U;
  uint32_t pre_us  = 25U;

  if (probe.i_peak_ma >= 14000U && probe.t_peak_us < 25)
  {
    shot_mv = 5500;
    shot_us = 80U;
    smp = ADC_SAMPLETIME_3CYCLES; cyc = 3U; pre_us = 20U;
  }
  else
  {
    uint32_t denom = (probe.i_peak_ma > 150U) ? probe.i_peak_ma : 150U;
    shot_us = (40U * 24000U) / denom;
    if (shot_us < 80U)   shot_us = 80U;
    if (shot_us > 2600U) shot_us = 2600U;

    uint32_t need_us = shot_us + 120U;
    uint32_t win_3   = (N_SAMPLES * (3U  + 12U)) / clk_mhz;
    uint32_t win_15  = (N_SAMPLES * (15U + 12U)) / clk_mhz;
    uint32_t win_28  = (N_SAMPLES * (28U + 12U)) / clk_mhz;

    if (need_us <= win_3)       { smp = ADC_SAMPLETIME_3CYCLES;  cyc = 3U;  pre_us = 25U; }
    else if (need_us <= win_15) { smp = ADC_SAMPLETIME_15CYCLES; cyc = 15U; pre_us = 35U; }
    else if (need_us <= win_28) { smp = ADC_SAMPLETIME_28CYCLES; cyc = 28U; pre_us = 45U; }
    else                        { smp = ADC_SAMPLETIME_56CYCLES; cyc = 56U; pre_us = 60U; }
  }
  uint32_t dt_ns = ((cyc + 12U) * 1000U + clk_mhz / 2U) / clk_mhz;

  // --- STAGE 3: DCR (2 Discarded + 5 Recorded 20ms Cycles) ---
  uint32_t t0 = HAL_GetTick();
  discharge_set(1);
  while (read_vcap_v() > 0.15f && (HAL_GetTick() - t0) < 2500) HAL_Delay(10);
  discharge_set(0);
  HAL_Delay(5);

  lin_force_high();
  HAL_Delay(2);
  charge_set(1);
  HAL_Delay(80);

  float sp, sm, vc, sh; uint32_t n_dcr; uint8_t sd_dcr;
  for (int w = 0; w < 2; w++) measure_dcr_raw(&sp, &sm, &vc, &sh, &n_dcr, &sd_dcr);

  float dcr_sp[5], dcr_sm[5], dcr_vc[5], dcr_sh[5];
  uint32_t dcr_n[5]; uint8_t dcr_sd[5];
  for (int k = 0; k < 5; k++)
  {
    measure_dcr_raw(&dcr_sp[k], &dcr_sm[k], &dcr_vc[k], &dcr_sh[k], &dcr_n[k], &dcr_sd[k]);
  }
  charge_set(0);
  lin_force_low();

  // Open-circuit check: Vcap rose high during DCR with zero shunt current & zero probe current
  if (dcr_vc[4] > 2.5f && dcr_sh[4] < 4.5f && probe.i_peak_ma < 100U)
  {
    t0 = HAL_GetTick();
    discharge_set(1);
    while (read_vcap_v() > 0.25f && (HAL_GetTick() - t0) < 2500) HAL_Delay(10);
    all_off();
    fmt_f(fv, sizeof(fv), dcr_vc[4], 2);
    snprintf(line, sizeof(line), "ERR,NO_INDUCTOR (Open circuit: Vcap_dcr=%sV, I_probe=%lumA)\r\n",
             fv, (unsigned long)probe.i_peak_ma);
    usb_send_str(line);
    return;
  }

  for (int k = 0; k < 5; k++)
  {
    snprintf(line, sizeof(line), "DCR,%d,%ld,%ld,%ld,%ld,%lu,%u\r\n",
             k + 1,
             (long)(dcr_sp[k] + 0.5f), (long)(dcr_sm[k] + 0.5f),
             (long)(dcr_vc[k] * 1000.0f + 0.5f), (long)(dcr_sh[k] + 0.5f),
             (unsigned long)dcr_n[k], dcr_sd[k]);
    usb_send_str(line);
  }

  // --- STAGE 4: Warm-Up Pulses Right Before Recorded Shots ---
  for (uint8_t w = 0; w < n_warmup; w++)
  {
    (void)run_pulse_test(0, shot_mv, pre_us, shot_us, smp, dt_ns, 0);
  }

  // --- STAGE 5: Recorded Full Saturation Pulses ---
  for (uint8_t k = 1; k <= n_shots; k++)
  {
    (void)run_pulse_test((int)k, shot_mv, pre_us, shot_us, smp, dt_ns, 1);
  }

  // Safe discharge finish
  t0 = HAL_GetTick();
  discharge_set(1);
  while (read_vcap_v() > 0.25f && (HAL_GetTick() - t0) < 2500) HAL_Delay(10);
  discharge_set(0);

  usb_send_str("=== DONE ===\r\n");
  HAL_GPIO_WritePin(GPIOC, GPIO_PIN_13, GPIO_PIN_SET);
}


static void handle_command(char *cmd)
{
  char line[180], f1[16], f2[16], f3[16];
  for (char *p = cmd; *p; p++) *p = (char)toupper((unsigned char)*p);
  while (*cmd == ' ') cmd++;

  if (strcmp(cmd, "HELP") == 0)
  {
    usb_send_str("CMDS: TEST [warmup] [shots], INFO, STOP, ADC_CLK <42|21>, HOLD_RAIL, HOLD_DCR,\r\n"
                 "      CAL_VREF <mV>, CAL_VCAP <V>, CAL_RCHG <ohm>, CAL_SHUNT <v_sh_mV> <v_res_V>,\r\n"
                 "      CAL_S1 <mV>, CAL_S2 <mV>, CAL_ZERO, CAL_LOOP <known_R_ohm>, SAVE, DEFAULTS\r\n");
  }
  else if (strcmp(cmd, "INFO") == 0)
  {
    send_info();
  }
  else if (strcmp(cmd, "STOP") == 0)
  {
    all_off();
    usb_send_str("OK,STOPPED\r\n");
  }
  else if (strncmp(cmd, "TEST", 4) == 0 && (cmd[4] == '\0' || cmd[4] == ' '))
  {
    uint8_t w = 2U, n = 5U;
    if (cmd[4] == ' ')
    {
      const char *p2 = NULL;
      int wi = (int)(parse_float(cmd + 4, &p2) + 0.5f);
      int ni = (int)(parse_float(p2, NULL) + 0.5f);
      if (wi >= 0 && wi <= 5)  w = (uint8_t)wi;
      if (ni >= 1 && ni <= 10) n = (uint8_t)ni;
    }
    run_inductor_test(w, n);
  }
  else if (strncmp(cmd, "ADC_CLK", 7) == 0)
  {
    float mhz = parse_float(cmd + 7, NULL);
    if (mhz > 30.0f)
    {
      adc_set_clock_mode(1);
      usb_send_str("OK,ADC_CLK=42MHz (2.80 MSPS @ 3cyc)\r\n");
    }
    else if (mhz > 10.0f)
    {
      adc_set_clock_mode(0);
      usb_send_str("OK,ADC_CLK=21MHz (1.40 MSPS @ 3cyc)\r\n");
    }
    else usb_send_str("ERR,USAGE: ADC_CLK 42 or ADC_CLK 21\r\n");
  }
  else if (strcmp(cmd, "HOLD_RAIL") == 0)
  {
    all_off();
    charge_set(1);
    HAL_Delay(1300);
    hold_mode = 1;
    hold_start_ms = HAL_GetTick();
    hold_last_print = 0;
    HAL_GPIO_WritePin(GPIOC, GPIO_PIN_13, GPIO_PIN_RESET);
    usb_send_str("OK,HOLD_RAIL (measure Vcap with DMM, send CAL_VCAP <V> or STOP)\r\n");
  }
  else if (strcmp(cmd, "HOLD_DCR") == 0)
  {
    all_off();
    uint32_t t0 = HAL_GetTick();
    discharge_set(1);
    while (read_vcap_v() > 0.25f && (HAL_GetTick() - t0) < 2500) HAL_Delay(10);
    discharge_set(0);
    HAL_Delay(5);

    lin_force_high();
    HAL_Delay(2);
    charge_set(1);
    HAL_Delay(100);

    hold_mode = 2;
    hold_start_ms = HAL_GetTick();
    hold_last_print = 0;
    HAL_GPIO_WritePin(GPIOC, GPIO_PIN_13, GPIO_PIN_RESET);

    if (read_vcap_v() > 2.5f)
      usb_send_str("WARN,VCAP_HIGH (Q1 did NOT turn ON or DUT is open - check PB10/LO1/SD!)\r\n");
    else
      usb_send_str("OK,HOLD_DCR (10s auto-off; read DMM quickly then send STOP)\r\n");
  }
  else if (strncmp(cmd, "CAL_VREF", 8) == 0)
  {
    float v = parse_float(cmd + 8, NULL);
    if (v > 2800.0f && v < 3600.0f)
    {
      cal.vref_mv = v;
      fmt_f(f1, 16, cal.vref_mv, 1);
      snprintf(line, sizeof(line), "OK,VREF=%smV\r\n", f1);
      usb_send_str(line);
    }
    else usb_send_str("ERR,VREF_RANGE\r\n");
  }
  else if (strncmp(cmd, "CAL_VCAP", 8) == 0)
  {
    float v_true = parse_float(cmd + 8, NULL);
    uint32_t sum = 0;
    for (int i = 0; i < 16; i++) sum += adc_read_single(ADC_CHANNEL_3);
    float v_pin_mv = ((float)sum / 16.0f) * (cal.vref_mv / 4095.0f);
    if (v_true > 2.0f && v_pin_mv > 200.0f)
    {
      cal.vcap_div = (v_true * 1000.0f) / v_pin_mv;
      last_vrail_v = v_true;
      fmt_f(f1, 16, cal.vcap_div, 4);
      snprintf(line, sizeof(line), "OK,VCAP_DIV=%s\r\n", f1);
      usb_send_str(line);
    }
    else usb_send_str("ERR,VCAP_LOW (run HOLD_RAIL first)\r\n");
  }
  else if (strncmp(cmd, "CAL_RCHG", 8) == 0)
  {
    float r = parse_float(cmd + 8, NULL);
    if (r > 20.0f && r < 200.0f)
    {
      cal.r_chg_ohm = r;
      fmt_f(f1, 16, cal.r_chg_ohm, 3);
      snprintf(line, sizeof(line), "OK,R_CHG=%sohm\r\n", f1);
      usb_send_str(line);
    }
    else usb_send_str("ERR,USAGE: CAL_RCHG <ohm>\r\n");
  }
  else if (strncmp(cmd, "CAL_SHUNT", 9) == 0)
  {
    const char *p2 = NULL;
    float v_sh_mv = parse_float(cmd + 9, &p2);
    float v_res_v = parse_float(p2, NULL);
    if (v_sh_mv > 1.0f && v_res_v > 2.0f)
    {
      float i_ma = (v_res_v / cal.r_chg_ohm) * 1000.0f;
      cal.r_shunt_ohm = v_sh_mv / i_ma;
      fmt_f(f1, 16, cal.r_shunt_ohm, 4);
      fmt_f(f2, 16, i_ma, 1);
      snprintf(line, sizeof(line), "OK,R_SHUNT=%sohm (I=%smA)\r\n", f1, f2);
      usb_send_str(line);
    }
    else usb_send_str("ERR,USAGE: CAL_SHUNT <v_shunt_mV> <v_330ohm_bank_V>\r\n");
  }
  else if (strncmp(cmd, "CAL_S1", 6) == 0)
  {
    float v1_mv = parse_float(cmd + 6, NULL);
    all_off();
    uint32_t t0 = HAL_GetTick();
    discharge_set(1);
    while (read_vcap_v() > 0.25f && (HAL_GetTick() - t0) < 2500) HAL_Delay(10);
    discharge_set(0);
    HAL_Delay(5);
    lin_force_high();
    HAL_Delay(2);
    charge_set(1);
    HAL_Delay(120);

    float sp, sm, vc, sh; uint32_t n; uint8_t sd;
    measure_dcr_raw(&sp, &sm, &vc, &sh, &n, &sd);
    all_off();

    fmt_f(f1, 16, sp, 1); fmt_f(f2, 16, sm, 1); fmt_f(f3, 16, vc, 3);
    if (v1_mv > 1.0f && sp < 3100.0f && sm < 3100.0f)
    {
      s1_sp_mv = sp; s1_sm_mv = sm; s1_true_mv = v1_mv; s1_valid = 1;
      snprintf(line, sizeof(line), "OK,S1_SAVED (Sp=%smV Sm=%smV Vcap=%sV)\r\n", f1, f2, f3);
      usb_send_str(line);
    }
    else
    {
      snprintf(line, sizeof(line), "ERR,S1_INVALID (Sp=%smV Sm=%smV Vcap=%sV)\r\n", f1, f2, f3);
      usb_send_str(line);
    }
  }
  else if (strncmp(cmd, "CAL_S2", 6) == 0)
  {
    float v2_mv = parse_float(cmd + 6, NULL);
    all_off();
    uint32_t t0 = HAL_GetTick();
    discharge_set(1);
    while (read_vcap_v() > 0.25f && (HAL_GetTick() - t0) < 2500) HAL_Delay(10);
    discharge_set(0);
    HAL_Delay(5);
    lin_force_high();
    HAL_Delay(2);
    charge_set(1);
    HAL_Delay(120);

    float sp, sm, vc, sh; uint32_t n; uint8_t sd;
    measure_dcr_raw(&sp, &sm, &vc, &sh, &n, &sd);
    all_off();

    if (s1_valid && (v2_mv - s1_true_mv) > 20.0f && sp < 3250.0f && sm < 3250.0f)
    {
      cal.gain_sp = (sp - s1_sp_mv) / (v2_mv - s1_true_mv);
      cal.off_sp_mv = (s1_sp_mv / cal.gain_sp) - s1_true_mv;
      cal.gain_sm = (sm - s1_sm_mv) / (v2_mv - s1_true_mv);
      cal.off_sm_mv = (s1_sm_mv / cal.gain_sm) - s1_true_mv;
      cal.zero_diff_mv = 0.0f;
      fmt_f(f1, 16, cal.gain_sp, 3); fmt_f(f2, 16, cal.gain_sm, 3);
      snprintf(line, sizeof(line), "OK,GAIN_SP=%s,GAIN_SM=%s\r\n", f1, f2);
      usb_send_str(line);
    }
    else
    {
      fmt_f(f1, 16, sp, 1); fmt_f(f2, 16, sm, 1); fmt_f(f3, 16, v2_mv - s1_true_mv, 1);
      snprintf(line, sizeof(line), "ERR,S2_INVALID (s1=%u dV=%smV Sp=%smV Sm=%smV)\r\n",
               (unsigned)s1_valid, f3, f1, f2);
      usb_send_str(line);
    }
  }
  else if (strcmp(cmd, "CAL_ZERO") == 0)
  {
    all_off();
    uint32_t t0 = HAL_GetTick();
    discharge_set(1);
    while (read_vcap_v() > 0.25f && (HAL_GetTick() - t0) < 2500) HAL_Delay(10);
    discharge_set(0);
    HAL_Delay(5);
    lin_force_high();
    HAL_Delay(2);
    charge_set(1);
    HAL_Delay(120);

    float sp, sm, vc, sh; uint32_t n; uint8_t sd;
    measure_dcr_raw(&sp, &sm, &vc, &sh, &n, &sd);
    all_off();

    float vp_in = (sp / cal.gain_sp) - cal.off_sp_mv;
    float vm_in = (sm / cal.gain_sm) - cal.off_sm_mv;
    cal.zero_diff_mv = vp_in - vm_in;
    fmt_f(f1, 16, cal.zero_diff_mv, 3);
    snprintf(line, sizeof(line), "OK,ZERO_DIFF=%smV\r\n", f1);
    usb_send_str(line);
  }
  else if (strncmp(cmd, "CAL_LOOP", 8) == 0)
  {
    float r_known = parse_float(cmd + 8, NULL);
    if (r_known >= 0.4f && r_known <= 5.0f)
    {
      all_off();
      set_vcap_mv(8000, 2000);
      float vb = read_vcap_v();
      ADC_ChannelConfTypeDef sConfig = {0};
      sConfig.Channel = ADC_CHANNEL_4; sConfig.Rank = 1; sConfig.SamplingTime = ADC_SAMPLETIME_3CYCLES;
      HAL_ADC_ConfigChannel(&hadc1, &sConfig);
      lin_arm_one_pulse(20, 50);
      dma_done = 0;
      HAL_SuspendTick();
      hadc1.Instance->CR2 |= ADC_CR2_CONT;
      HAL_ADC_Start_DMA(&hadc1, (uint32_t *)dma_buf, 256);
      TIM2->CR1 |= TIM_CR1_CEN;
      uint32_t g = 500000U;
      while (!dma_done && --g) {}
      lin_force_low();
      HAL_ADC_Stop_DMA(&hadc1);
      hadc1.Instance->CR2 &= ~(ADC_CR2_CONT | ADC_CR2_DMA);
      HAL_ResumeTick();
      HAL_Delay(2);
      float va = read_vcap_v();

      float dt_us = 15.0f / (adc_42mhz ? 42.0f : 21.0f);
      int i_a_idx = (int)(35.0f / dt_us);
      int i_b_idx = (int)(65.0f / dt_us);
      if (i_a_idx < 20)  i_a_idx = 20;
      if (i_b_idx > 250) i_b_idx = 250;

      float base = 0.0f, plat = 0.0f;
      for (int i = 0; i < 16; i++) base += dma_buf[i];
      for (int i = i_a_idx; i < i_b_idx; i++) plat += dma_buf[i];
      base /= 16.0f;
      plat /= (float)(i_b_idx - i_a_idx);

      float i_a = ((plat - base) * (cal.vref_mv / 4095.0f) / 1000.0f) / cal.r_shunt_ohm;
      if (i_a > 1.0f)
      {
        float r_tot = (0.5f * (vb + va)) / i_a;
        float r_ext = r_tot - cal.r_shunt_ohm - r_known;
        if (r_ext < 0.0f) r_ext = 0.0f;
        cal.r_loop_extra_ohm = r_ext;
        fmt_f(f1, 16, r_ext * 1000.0f, 1);
        fmt_f(f2, 16, i_a, 2);
        snprintf(line, sizeof(line), "OK,R_LOOP_EXTRA=%smOhm (I=%sA)\r\n", f1, f2);
        usb_send_str(line);
      }
      else usb_send_str("ERR,I_TOO_LOW\r\n");
    }
    else usb_send_str("ERR,USAGE: CAL_LOOP <0.4..5.0 ohm>\r\n");
  }
  else if (strcmp(cmd, "SAVE") == 0)
  {
    all_off();
    usb_send_str(cal_save_flash() ? "OK,SAVED_TO_FLASH\r\n" : "ERR,FLASH_FAIL\r\n");
  }
  else if (strcmp(cmd, "DEFAULTS") == 0)
  {
    cal_load_defaults();
    usb_send_str("OK,DEFAULTS_LOADED (send SAVE to store)\r\n");
  }
  else
  {
    usb_send_str("ERR,UNKNOWN_CMD (send HELP)\r\n");
  }
}
/* USER CODE END 0 */



/**
  * @brief  The application entry point.
  * @retval int
  */
int main(void)
{

  /* USER CODE BEGIN 1 */

  /* USER CODE END 1 */

  /* MCU Configuration--------------------------------------------------------*/

  /* Reset of all peripherals, Initializes the Flash interface and the Systick. */
  HAL_Init();

  /* USER CODE BEGIN Init */

  /* USER CODE END Init */

  /* Configure the system clock */
  SystemClock_Config();

  /* USER CODE BEGIN SysInit */

  /* USER CODE END SysInit */

  /* Initialize all configured peripherals */
  MX_GPIO_Init();
  MX_DMA_Init();
  MX_USB_DEVICE_Init();
  MX_ADC1_Init();
  MX_TIM2_Init();
  /* USER CODE BEGIN 2 */
    cal_load_flash();
    adc_set_clock_mode(1); // Boot at 42 MHz ADC overclock (send "ADC_CLK 21" anytime to compare)
    all_off();
    uint8_t prev_btn = GPIO_PIN_SET;
    /* USER CODE END 2 */

   /* Infinite loop */
    /* USER CODE BEGIN WHILE */
     while (1)
     {
       /* USER CODE END WHILE */

       /* USER CODE BEGIN 3 */
       // 1. Handle incoming 2-way USB commands
       if (rx_ready)
       {
         char cmd_copy[96];
         memcpy(cmd_copy, rx_buf, sizeof(cmd_copy));
         rx_idx = 0;
         rx_ready = 0;
         handle_command(cmd_copy);
       }

       // 2. Physical KEY button still triggers a full TEST
       uint8_t curr_btn = HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_0);
       if (prev_btn == GPIO_PIN_SET && curr_btn == GPIO_PIN_RESET)
       {
         HAL_Delay(30);
         if (HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_0) == GPIO_PIN_RESET)
         {
            run_inductor_test(2, 5);

         }
       }
       prev_btn = curr_btn;

       // 3. Periodic live readout + safety auto-off (10s for HOLD_DCR, 30s for HOLD_RAIL)
       if (hold_mode != 0)
       {
         uint32_t now = HAL_GetTick();
         uint32_t limit_ms = (hold_mode == 2) ? 10000U : 30000U;
         if ((now - hold_start_ms) > limit_ms)
         {
           all_off();
           usb_send_str("AUTO_STOP,TIMEOUT\r\n");
         }
         else if ((now - hold_last_print) > 1000U)
         {
           hold_last_print = now;
           send_info();
         }
       }

       HAL_Delay(10);
     }
     /* USER CODE END 3 */
 }

/**
  * @brief System Clock Configuration
  * @retval None
  */
void SystemClock_Config(void)
{
  RCC_OscInitTypeDef RCC_OscInitStruct = {0};
  RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};

  /** Configure the main internal regulator output voltage
  */
  __HAL_RCC_PWR_CLK_ENABLE();
  __HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE2);

  /** Initializes the RCC Oscillators according to the specified parameters
  * in the RCC_OscInitTypeDef structure.
  */
  RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSE;
  RCC_OscInitStruct.HSEState = RCC_HSE_ON;
  RCC_OscInitStruct.PLL.PLLState = RCC_PLL_ON;
  RCC_OscInitStruct.PLL.PLLSource = RCC_PLLSOURCE_HSE;
  RCC_OscInitStruct.PLL.PLLM = 25;
  RCC_OscInitStruct.PLL.PLLN = 336;
  RCC_OscInitStruct.PLL.PLLP = RCC_PLLP_DIV4;
  RCC_OscInitStruct.PLL.PLLQ = 7;
  if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK)
  {
    Error_Handler();
  }

  /** Initializes the CPU, AHB and APB buses clocks
  */
  RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK|RCC_CLOCKTYPE_SYSCLK
                              |RCC_CLOCKTYPE_PCLK1|RCC_CLOCKTYPE_PCLK2;
  RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
  RCC_ClkInitStruct.AHBCLKDivider = RCC_SYSCLK_DIV1;
  RCC_ClkInitStruct.APB1CLKDivider = RCC_HCLK_DIV2;
  RCC_ClkInitStruct.APB2CLKDivider = RCC_HCLK_DIV1;

  if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_2) != HAL_OK)
  {
    Error_Handler();
  }
}

/**
  * @brief ADC1 Initialization Function
  * @param None
  * @retval None
  */
static void MX_ADC1_Init(void)
{

  /* USER CODE BEGIN ADC1_Init 0 */

  /* USER CODE END ADC1_Init 0 */

  ADC_ChannelConfTypeDef sConfig = {0};

  /* USER CODE BEGIN ADC1_Init 1 */

  /* USER CODE END ADC1_Init 1 */

  /** Configure the global features of the ADC (Clock, Resolution, Data Alignment and number of conversion)
  */
  hadc1.Instance = ADC1;
  hadc1.Init.ClockPrescaler = ADC_CLOCK_SYNC_PCLK_DIV4;
  hadc1.Init.Resolution = ADC_RESOLUTION_12B;
  hadc1.Init.ScanConvMode = DISABLE;
  hadc1.Init.ContinuousConvMode = DISABLE;
  hadc1.Init.DiscontinuousConvMode = DISABLE;
  hadc1.Init.ExternalTrigConvEdge = ADC_EXTERNALTRIGCONVEDGE_NONE;
  hadc1.Init.ExternalTrigConv = ADC_SOFTWARE_START;
  hadc1.Init.DataAlign = ADC_DATAALIGN_RIGHT;
  hadc1.Init.NbrOfConversion = 1;
  hadc1.Init.DMAContinuousRequests = DISABLE;
  hadc1.Init.EOCSelection = ADC_EOC_SINGLE_CONV;
  if (HAL_ADC_Init(&hadc1) != HAL_OK)
  {
    Error_Handler();
  }

  /** Configure for the selected ADC regular channel its corresponding rank in the sequencer and its sample time.
  */
  sConfig.Channel = ADC_CHANNEL_1;
  sConfig.Rank = 1;
  sConfig.SamplingTime = ADC_SAMPLETIME_3CYCLES;
  if (HAL_ADC_ConfigChannel(&hadc1, &sConfig) != HAL_OK)
  {
    Error_Handler();
  }
  /* USER CODE BEGIN ADC1_Init 2 */

  /* USER CODE END ADC1_Init 2 */

}

/**
  * @brief TIM2 Initialization Function
  * @param None
  * @retval None
  */
static void MX_TIM2_Init(void)
{

  /* USER CODE BEGIN TIM2_Init 0 */

  /* USER CODE END TIM2_Init 0 */

  TIM_ClockConfigTypeDef sClockSourceConfig = {0};
  TIM_MasterConfigTypeDef sMasterConfig = {0};
  TIM_OC_InitTypeDef sConfigOC = {0};

  /* USER CODE BEGIN TIM2_Init 1 */

  /* USER CODE END TIM2_Init 1 */
  htim2.Instance = TIM2;
  htim2.Init.Prescaler = 83;
  htim2.Init.CounterMode = TIM_COUNTERMODE_UP;
  htim2.Init.Period = 1000;
  htim2.Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;
  htim2.Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_DISABLE;
  if (HAL_TIM_Base_Init(&htim2) != HAL_OK)
  {
    Error_Handler();
  }
  sClockSourceConfig.ClockSource = TIM_CLOCKSOURCE_INTERNAL;
  if (HAL_TIM_ConfigClockSource(&htim2, &sClockSourceConfig) != HAL_OK)
  {
    Error_Handler();
  }
  if (HAL_TIM_PWM_Init(&htim2) != HAL_OK)
  {
    Error_Handler();
  }
  if (HAL_TIM_OnePulse_Init(&htim2, TIM_OPMODE_SINGLE) != HAL_OK)
  {
    Error_Handler();
  }
  sMasterConfig.MasterOutputTrigger = TIM_TRGO_RESET;
  sMasterConfig.MasterSlaveMode = TIM_MASTERSLAVEMODE_DISABLE;
  if (HAL_TIMEx_MasterConfigSynchronization(&htim2, &sMasterConfig) != HAL_OK)
  {
    Error_Handler();
  }
  sConfigOC.OCMode = TIM_OCMODE_PWM2;
  sConfigOC.Pulse = 0;
  sConfigOC.OCPolarity = TIM_OCPOLARITY_HIGH;
  sConfigOC.OCFastMode = TIM_OCFAST_DISABLE;
  if (HAL_TIM_PWM_ConfigChannel(&htim2, &sConfigOC, TIM_CHANNEL_3) != HAL_OK)
  {
    Error_Handler();
  }
  /* USER CODE BEGIN TIM2_Init 2 */

  /* USER CODE END TIM2_Init 2 */
  HAL_TIM_MspPostInit(&htim2);

}

/**
  * Enable DMA controller clock
  */
static void MX_DMA_Init(void)
{

  /* DMA controller clock enable */
  __HAL_RCC_DMA2_CLK_ENABLE();

  /* DMA interrupt init */
  /* DMA2_Stream0_IRQn interrupt configuration */
  HAL_NVIC_SetPriority(DMA2_Stream0_IRQn, 0, 0);
  HAL_NVIC_EnableIRQ(DMA2_Stream0_IRQn);

}

/**
  * @brief GPIO Initialization Function
  * @param None
  * @retval None
  */
static void MX_GPIO_Init(void)
{
  GPIO_InitTypeDef GPIO_InitStruct = {0};
  /* USER CODE BEGIN MX_GPIO_Init_1 */

  /* USER CODE END MX_GPIO_Init_1 */

  /* GPIO Ports Clock Enable */
  __HAL_RCC_GPIOC_CLK_ENABLE();
  __HAL_RCC_GPIOH_CLK_ENABLE();
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();

  /*Configure GPIO pin Output Level */
  HAL_GPIO_WritePin(GPIOC, GPIO_PIN_13, GPIO_PIN_RESET);

  /*Configure GPIO pin Output Level */
  HAL_GPIO_WritePin(GPIOB, GPIO_PIN_7|GPIO_PIN_8, GPIO_PIN_RESET);

  /*Configure GPIO pin : PC13 */
  GPIO_InitStruct.Pin = GPIO_PIN_13;
  GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP;
  GPIO_InitStruct.Pull = GPIO_NOPULL;
  GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(GPIOC, &GPIO_InitStruct);

  /*Configure GPIO pin : PA0 */
  GPIO_InitStruct.Pin = GPIO_PIN_0;
  GPIO_InitStruct.Mode = GPIO_MODE_INPUT;
  GPIO_InitStruct.Pull = GPIO_PULLUP;
  HAL_GPIO_Init(GPIOA, &GPIO_InitStruct);

  /*Configure GPIO pins : PB7 PB8 */
  GPIO_InitStruct.Pin = GPIO_PIN_7|GPIO_PIN_8;
  GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP;
  GPIO_InitStruct.Pull = GPIO_NOPULL;
  GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(GPIOB, &GPIO_InitStruct);

  /*Configure GPIO pin : PB9 */
  GPIO_InitStruct.Pin = GPIO_PIN_9;
  GPIO_InitStruct.Mode = GPIO_MODE_INPUT;
  GPIO_InitStruct.Pull = GPIO_NOPULL;
  HAL_GPIO_Init(GPIOB, &GPIO_InitStruct);

  /* USER CODE BEGIN MX_GPIO_Init_2 */

  /* USER CODE END MX_GPIO_Init_2 */
}

/* USER CODE BEGIN 4 */

/* USER CODE END 4 */

/**
  * @brief  This function is executed in case of error occurrence.
  * @retval None
  */
void Error_Handler(void)
{
  /* USER CODE BEGIN Error_Handler_Debug */
  /* User can add his own implementation to report the HAL error return state */
  __disable_irq();
  while (1)
  {
  }
  /* USER CODE END Error_Handler_Debug */
}
#ifdef USE_FULL_ASSERT
/**
  * @brief  Reports the name of the source file and the source line number
  *         where the assert_param error has occurred.
  * @param  file: pointer to the source file name
  * @param  line: assert_param error line source number
  * @retval None
  */
void assert_failed(uint8_t *file, uint32_t line)
{
  /* USER CODE BEGIN 6 */
  /* User can add his own implementation to report the file name and line number,
     ex: printf("Wrong parameters value: file %s on line %d\r\n", file, line) */
  /* USER CODE END 6 */
}
#endif /* USE_FULL_ASSERT */
