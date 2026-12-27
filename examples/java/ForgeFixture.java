public final class ForgeFixture {
    private ForgeFixture() {}
    public static int bonus(int score) {
        return Math.max(0, score) * 2 + 3;
    }
}
